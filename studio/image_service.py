"""Adaptador opcional para respostas de imagens no formato b64_json."""
import base64
from io import BytesIO
import json
import os
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image

from .media import Cancelled

MAX_RESPONSE = 32 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def generate(prompt, endpoint, model, cancel):
    url = urlsplit(endpoint)
    if url.scheme != 'https' or not url.hostname or url.username or url.password:
        raise ValueError('Informe uma URL HTTPS de serviço sem credenciais no endereço.')
    key = os.environ.get('FREQUENCY_STUDIO_IMAGE_API_KEY', '')
    if not key:
        raise ValueError('Defina FREQUENCY_STUDIO_IMAGE_API_KEY antes de abrir o aplicativo.')
    if cancel.is_set():
        raise Cancelled()
    payload = json.dumps({'model': model, 'prompt': prompt, 'n': 1},
                         ensure_ascii=False).encode('utf-8')
    request = Request(endpoint, payload, headers={'Content-Type': 'application/json',
                                                   'Authorization': 'Bearer '+key})
    with build_opener(NoRedirect()).open(request, timeout=30) as response:
        chunks = bytearray()
        while block := response.read(65536):
            if cancel.is_set():
                raise Cancelled()
            chunks.extend(block)
            if len(chunks) > MAX_RESPONSE:
                raise ValueError('A imagem excede o limite de resposta de 32 MiB.')
    data = json.loads(chunks)
    encoded = data['data'][0].get('b64_json')
    if not encoded:
        raise ValueError('O serviço deve retornar a imagem em data[0].b64_json.')
    with Image.open(BytesIO(base64.b64decode(encoded, validate=True))) as image:
        return image.convert('RGB')
