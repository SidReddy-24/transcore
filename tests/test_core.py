import socket
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

from transcore.config import ConfigError, load_config
from transcore.ffcmd import _prepare_input, _prepare_output, build_spts_command, udp_url_with_port
from transcore.app import allocate_spts_outputs, create_app
from transcore.supervisor import Supervisor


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
  - {id: news, input: udp://@239.1.1.1:5000, output: udp://239.1.1.2:6000, profile: sd, program_id: 101, service_id: 201, input_local_address: 192.168.10.20, output_local_address: 192.168.20.30, video_stream_index: 0, audio_stream_index: 1}
  - {id: sports, name: Sports, input: udp://@239.1.1.1:5000, output: udp://239.1.1.2:6000, profile: sd, program_id: 102, service_id: 202, input_local_address: 192.168.10.20, output_local_address: 192.168.20.30, video_stream_index: 2, audio_stream_index: 3}
""", encoding="utf-8")

    def test_udp_urls_are_normalized_and_receive_options_added(self):
        self.assertEqual(_prepare_input("UDP:///239.1.1.1:5000"),
                         "udp://239.1.1.1:5000?fifo_size=32768&overrun_nonfatal=1&reuse=1")
        self.assertEqual(_prepare_output("UDP://239.1.1.2:6000"),
                         "udp://239.1.1.2:6000?pkt_size=1316")
        self.assertEqual(_prepare_output("UDP://@239.1.1.2:6000"),
                         "udp://239.1.1.2:6000?pkt_size=1316")

    def test_selected_interface_is_added_to_input_and_output(self):
        self.assertEqual(
            _prepare_input("udp://@239.1.1.1:5000", "192.168.10.20"),
            "udp://@239.1.1.1:5000?fifo_size=32768&overrun_nonfatal=1&reuse=1&localaddr=192.168.10.20")
        self.assertEqual(
            _prepare_output("udp://239.1.1.2:6000?ttl=8", "192.168.10.20"),
            "udp://239.1.1.2:6000?ttl=8&pkt_size=1316&localaddr=192.168.10.20")

    def test_spts_maps_only_the_selected_input_program(self):
        cfg = load_config(self.config_path)
        news, sports = [build_spts_command(ch, "ffmpeg.exe") for ch in cfg.channels]
        self.assertEqual(news.count("-program"), 1)
        self.assertIn("0:p:101:v:0", news)
        self.assertIn("0:p:101:a:0", news)
        self.assertNotIn("0:p:102:v:0", news)
        self.assertNotIn("0:p:102:a:0", news)
        self.assertIn("title=news:program_num=201:st=0:st=1", news)
        self.assertIn("0:p:102:v:0", sports)
        self.assertIn("0:p:102:a:0", sports)
        self.assertIn("title=Sports:program_num=202:st=0:st=1", sports)
        self.assertIn("aresample=async=1000:first_pts=0", news)
        self.assertIn("-err_detect ignore_err", " ".join(news))
        self.assertIn("-c:a:0 mp2", " ".join(news))
        self.assertIn("udp://@239.1.1.1:5000?fifo_size=32768&overrun_nonfatal=1&reuse=1&localaddr=192.168.10.20", news)
        self.assertIn("udp://239.1.1.2:6000?pkt_size=1316&localaddr=192.168.20.30", news)
        self.assertEqual(news, build_spts_command(cfg.channels[0], "ffmpeg.exe"))

    def test_allocates_one_unique_output_port_per_spts(self):
        self.assertEqual(
            allocate_spts_outputs("UDP://@239.1.1.2:6000?ttl=8", 3,
                                  {("239.1.1.2", 6000), ("239.1.1.2", 6002)}),
            ["udp://239.1.1.2:6001?ttl=8", "udp://239.1.1.2:6003?ttl=8",
             "udp://239.1.1.2:6004?ttl=8"])
        self.assertEqual(udp_url_with_port("udp://239.1.1.2:6000?ttl=8", 6005),
                         "udp://239.1.1.2:6005?ttl=8")


class SptsMigrationTests(unittest.TestCase):
    def test_splits_legacy_shared_mpts_destination_on_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "channels.yaml"
            path.write_text("""
channels:
  - {id: news, input: udp://@239.1.1.1:5000, output: udp://239.1.1.2:6000, service_id: 201, program_id: 101, autostart: false}
  - {id: sports, input: udp://@239.1.1.1:5000, output: udp://239.1.1.2:6000, service_id: 202, program_id: 102, autostart: false}
""", encoding="utf-8")
            cfg = load_config(path)
            sup = Supervisor(cfg)
            self.assertEqual([ch.output for ch in cfg.channels],
                             ["udp://239.1.1.2:6000", "udp://239.1.1.2:6001"])
            self.assertEqual(len(sup.groups), 2)


class NetworkInterfaceApiTests(unittest.TestCase):
    def test_lists_all_addressed_ipv4_interfaces_for_both_directions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "channels.yaml"
            path.write_text("channels: []\n", encoding="utf-8")
            addresses = {
                "Ethernet 1": [SimpleNamespace(family=socket.AF_INET, address="192.168.10.11")],
                "Ethernet 2": [SimpleNamespace(family=socket.AF_INET, address="192.168.20.12")],
                "Disconnected LAN": [SimpleNamespace(family=socket.AF_INET, address="192.168.30.13")],
                "Loopback": [SimpleNamespace(family=socket.AF_INET, address="127.0.0.1")],
                "Link local": [SimpleNamespace(family=socket.AF_INET, address="169.254.2.3")],
                "IPv6 only": [SimpleNamespace(family=socket.AF_INET6, address="fe80::1")],
            }
            stats = {
                "Ethernet 1": SimpleNamespace(isup=True),
                "Ethernet 2": SimpleNamespace(isup=True),
                "Disconnected LAN": SimpleNamespace(isup=False),
            }
            with patch("transcore.app.psutil.net_if_addrs", return_value=addresses), \
                    patch("transcore.app.psutil.net_if_stats", return_value=stats):
                app, _, _ = create_app(str(path))
                client = app.test_client()
                response = client.get("/api/interfaces")
                dashboard = client.get("/").get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        found = response.get_json()["interfaces"]
        self.assertEqual({entry["address"] for entry in found},
                         {"192.168.10.11", "192.168.20.12", "192.168.30.13"})
        self.assertFalse(next(entry for entry in found if entry["address"] == "192.168.30.13")["is_up"])
        self.assertIn('id="fInputLocalAddress"', dashboard)
        self.assertIn('id="fOutputLocalAddress"', dashboard)
        self.assertIn("for (const [index, select] of selectors.entries())", dashboard)
        self.assertNotIn("if (select.options.length > 1) continue;", dashboard)

if __name__ == "__main__":
    unittest.main()
