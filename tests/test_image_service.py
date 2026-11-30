import base64
from io import BytesIO
import json
from threading import Event

from PIL import Image

from studio import image_service


def test_image_request_decodes_b64(monkeypatch):
    image = BytesIO()
    Image.new('RGB',(32,16),'green').save(image,format='PNG')
    payload = json.dumps({'data':[{'b64_json':base64.b64encode(image.getvalue()).decode()}]})
    monkeypatch.setenv('FREQUENCY_STUDIO_IMAGE_API_KEY','token-de-teste')

    class TestClient:
        def open(self, request, timeout):
            assert request.get_header('Authorization') == 'Bearer token-de-teste'
            assert json.loads(request.data)['prompt'] == 'Floresta'
            return BytesIO(payload.encode())

    monkeypatch.setattr(image_service,'build_opener',lambda *args:TestClient())
    result = image_service.generate('Floresta','https://example.test/v1/images/generations','demo',Event())
    assert result.size == (32,16)
