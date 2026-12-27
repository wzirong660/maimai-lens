import unittest

from maimai_lens.qr_extract import normalize_qr


TOKEN = "MAID250721114514A3CD1B92DB40"


class QrNormalizeTest(unittest.TestCase):
    def test_standard_payload_is_kept(self):
        qr = "SGWC" + TOKEN
        self.assertEqual(normalize_qr(qr), qr)

    def test_wechat_url_is_converted(self):
        qr = "https://wq.waleak.net/qrcode/req/" + TOKEN + ".html?l=123&t=abc"
        self.assertEqual(normalize_qr(qr), "SGWC" + TOKEN)

    def test_raw_maid_and_copied_whitespace(self):
        qr = "  " + TOKEN[:20] + "\n" + TOKEN[20:] + "\ufeff "
        self.assertEqual(normalize_qr(qr), "SGWC" + TOKEN)

    def test_rejects_text_without_token(self):
        self.assertEqual(normalize_qr("hello world"), "")
        self.assertEqual(normalize_qr(""), "")


if __name__ == "__main__":
    unittest.main()
