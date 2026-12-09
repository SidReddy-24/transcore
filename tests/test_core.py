import tempfile
import unittest
from pathlib import Path

from transcore.config import ConfigError, load_config
from transcore.ffcmd import _prepare_input, _prepare_output, build_mpts_command
from transcore.app import create_app


class ConfigTests(unittest.TestCase):
    def write_config(self, body: str) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "channels.yaml"
        path.write_text(body, encoding="utf-8")
        return path

    def test_accepts_sd_cbr_and_vbr(self):
        cfg = load_config(self.write_config("""
channels:
  - id: news
    input: udp://239.1.1.1:5000
    output: udp://239.1.1.2:6000
    profile: sd
    overrides: {video_kbps: 2000, rate_mode: cbr}
  - id: sports
    input: udp://239.1.1.1:5000
    output: udp://239.1.1.2:6000
    profile: sd
    service_id: 102
    overrides: {video_kbps: 2500, rate_mode: vbr, vbr_min_kbps: 1500, vbr_max_kbps: 4000}
"""))
        self.assertEqual(len(cfg.channels), 2)
        self.assertEqual(cfg.channels[1].profile["rate_mode"], "vbr")

    def test_rejects_sd_bitrate_outside_customer_range(self):
        with self.assertRaisesRegex(ConfigError, "1500-4000"):
            load_config(self.write_config("""
channels:
  - id: bad
    input: in.ts
    output: out.ts
    profile: sd
    overrides: {video_kbps: 1200}
"""))

    def test_rejects_duplicate_service_ids(self):
        with self.assertRaisesRegex(ConfigError, "already used"):
            load_config(self.write_config("""
channels:
  - {id: one, input: in.ts, output: out.ts, service_id: 101}
  - {id: two, input: in.ts, output: out.ts, service_id: 101}
"""))

    def test_validates_and_stores_separate_local_interfaces(self):
        cfg = load_config(self.write_config("""
channels:
  - id: news
    input: udp://@239.1.1.1:5000
    output: udp://239.1.1.2:6000
    input_local_address: 192.168.10.20
    output_local_address: 192.168.20.30
"""))
        self.assertEqual(cfg.channels[0].input_local_address, "192.168.10.20")
        self.assertEqual(cfg.channels[0].output_local_address, "192.168.20.30")

    def test_legacy_interface_setting_populates_both_directions(self):
        cfg = load_config(self.write_config("""
channels:
  - id: news
    input: udp://@239.1.1.1:5000
    output: udp://239.1.1.2:6000
    local_address: 192.168.10.20
"""))
        self.assertEqual(cfg.channels[0].input_local_address, "192.168.10.20")
        self.assertEqual(cfg.channels[0].output_local_address, "192.168.10.20")

    def test_rejects_invalid_local_interface(self):
        with self.assertRaisesRegex(ConfigError, "IPv4 address"):
            load_config(self.write_config("""
channels:
  - id: bad
    input: udp://@239.1.1.1:5000
    output: udp://239.1.1.2:6000
    local_address: not-an-ip
"""))


class FfmpegCommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config_path = Path(temp.name) / "channels.yaml"
        self.config_path.write_text("""
channels:
  - {id: news, input: udp://@239.1.1.1:5000, output: udp://239.1.1.2:6000, profile: sd, service_id: 101, input_local_address: 192.168.10.20, output_local_address: 192.168.20.30, video_stream_index: 0, audio_stream_index: 1}
  - {id: sports, name: Sports, input: udp://@239.1.1.1:5000, output: udp://239.1.1.2:6000, profile: sd, service_id: 102, input_local_address: 192.168.10.20, output_local_address: 192.168.20.30, video_stream_index: 2, audio_stream_index: 3}
""", encoding="utf-8")

    def test_udp_urls_are_normalized_and_receive_options_added(self):
        self.assertEqual(_prepare_input("UDP:///239.1.1.1:5000"),
                         "udp://239.1.1.1:5000?fifo_size=5000000&overrun_nonfatal=1&reuse=1")
        self.assertEqual(_prepare_output("UDP://239.1.1.2:6000"),
                         "udp://239.1.1.2:6000?pkt_size=1316")
        self.assertEqual(_prepare_output("UDP://@239.1.1.2:6000"),
                         "udp://239.1.1.2:6000?pkt_size=1316")

    def test_selected_interface_is_added_to_input_and_output(self):
        self.assertEqual(
            _prepare_input("udp://@239.1.1.1:5000", "192.168.10.20"),
            "udp://@239.1.1.1:5000?fifo_size=5000000&overrun_nonfatal=1&reuse=1&localaddr=192.168.10.20")
        self.assertEqual(
            _prepare_output("udp://239.1.1.2:6000?ttl=8", "192.168.10.20"),
            "udp://239.1.1.2:6000?ttl=8&pkt_size=1316&localaddr=192.168.10.20")

    def test_mpts_maps_distinct_streams_and_programs(self):
        cfg = load_config(self.config_path)
        command = build_mpts_command(cfg.channels, "ffmpeg.exe")
        self.assertEqual(command.count("-program"), 2)
        self.assertIn("0:2", command)
        self.assertIn("0:3", command)
        self.assertIn("title=Sports:program_num=102:st=2:st=3", command)
        self.assertIn("udp://@239.1.1.1:5000?fifo_size=5000000&overrun_nonfatal=1&reuse=1&localaddr=192.168.10.20", command)
        self.assertIn("udp://239.1.1.2:6000?pkt_size=1316&localaddr=192.168.20.30", command)


class NetworkInterfaceApiTests(unittest.TestCase):
    def test_lists_active_non_loopback_ipv4_interfaces(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "channels.yaml"
            path.write_text("channels: []\n", encoding="utf-8")
            app, _, _ = create_app(str(path))
            response = app.test_client().get("/api/interfaces")
        self.assertEqual(response.status_code, 200)
        self.assertIn("interfaces", response.get_json())
        for interface in response.get_json()["interfaces"]:
            self.assertNotEqual(interface["address"], "127.0.0.1")

if __name__ == "__main__":
    unittest.main()
