"""API contract tests use a stub predictor; they do not evaluate the ML model."""

from io import BytesIO
import unittest

from PIL import Image

from irrigation_scheduler.app import ModelUnavailableError, create_app


class SoilApiTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def predictor(image):
            self.calls.append(image)
            return {"soil_class": "Black Soil", "model_score": 0.61}

        self.client = create_app(predictor, model_approved=True).test_client()

    @staticmethod
    def image_bytes():
        stream = BytesIO()
        Image.new("RGB", (12, 10), color=(80, 50, 20)).save(stream, format="JPEG")
        return stream.getvalue()

    def upload(self, content=None, filename="sample.jpg"):
        return self.client.post(
            "/predict",
            data={"file": (BytesIO(content if content is not None else self.image_bytes()), filename)},
            content_type="multipart/form-data",
        )

    def test_valid_image_returns_documented_schema_and_uses_decoded_image(self):
        response = self.upload()
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["status"], "classified")
        self.assertEqual(body["prediction"]["soil_class"], "Black Soil")
        self.assertEqual(body["prediction"]["score_interpretation"], "uncalibrated_softmax_score")
        self.assertEqual(len(self.calls), 1)

    def test_missing_file_is_rejected(self):
        response = self.client.post("/predict", data={})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"], "missing_file")

    def test_unsupported_extension_is_rejected(self):
        response = self.upload(filename="sample.gif")
        self.assertEqual(response.status_code, 415)
        self.assertEqual(self.calls, [])

    def test_corrupt_image_is_rejected(self):
        response = self.upload(b"not an image")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.calls, [])

    def test_oversized_upload_is_rejected(self):
        response = self.upload(b"x" * (5 * 1024 * 1024 + 1))
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.calls, [])

    def test_missing_model_returns_service_unavailable(self):
        def unavailable(_image):
            raise ModelUnavailableError("internal detail")

        response = create_app(unavailable, model_approved=True).test_client().post(
            "/predict",
            data={"file": (BytesIO(self.image_bytes()), "sample.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"internal detail", response.data)

    def test_invalid_predictor_result_returns_generic_json_error(self):
        client = create_app(
            lambda _image: {"soil_class": "Black Soil", "model_score": float("nan")},
            model_approved=True,
        ).test_client()
        response = client.post(
            "/predict",
            data={"file": (BytesIO(self.image_bytes()), "sample.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json()["error"], "inference_failed")
        self.assertNotIn(b"invalid response", response.data)

    def test_unapproved_model_is_not_served(self):
        response = create_app(lambda _image: self.fail("predictor must not run"), model_approved=False).test_client().post(
            "/predict",
            data={"file": (BytesIO(self.image_bytes()), "sample.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"], "model_not_released")


if __name__ == "__main__":
    unittest.main()
