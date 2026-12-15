import unittest,json,base64
from phone_push import valid_subscription
class PushTests(unittest.TestCase):
    def test_valid_and_rejected_endpoint(self):
        def key(n):return base64.urlsafe_b64encode(b"x"*n).decode().rstrip("=")
        p=dict(endpoint="https://fcm.googleapis.com/fcm/send/test",keys=dict(p256dh=key(65),auth=key(16)))
        self.assertIsNotNone(valid_subscription(json.dumps(p)))
        for url in ("http://fcm.googleapis.com/test","https://localhost/test","https://push.apple.com.evil.test/","https://fcm.googleapis.com:8080/x"):
            p["endpoint"]=url
            self.assertIsNone(valid_subscription(json.dumps(p)))
