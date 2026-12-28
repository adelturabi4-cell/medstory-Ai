import os
import httpx
from fastapi import HTTPException
from fastapi.responses import StreamingResponse

MEDICAL = os.getenv('MEDICAL_AI_URL', 'http://127.0.0.1:8012').rstrip('/')
MEDIA = os.getenv('MULTIMEDIA_URL', 'http://127.0.0.1:8014').rstrip('/')

def headers(media):
    prefix = 'MEDIA' if media else 'MEDICAL'
    result = {}
    if media:
        token = os.getenv('MEDSTORY_MEDIA_TOKEN')
        if not token:
            raise HTTPException(503, 'Media service authorization is missing.')
        result['Authorization'] = 'Bearer ' + token
    access_id = os.getenv(prefix + '_CF_ACCESS_CLIENT_ID')
    access_secret = os.getenv(prefix + '_CF_ACCESS_CLIENT_SECRET')
    if access_id and access_secret:
        result.update({'CF-Access-Client-Id': access_id, 'CF-Access-Client-Secret': access_secret})
    return result

def call(path, payload=None, *, files=None, fields=None, media=False):
    url = (MEDIA if media else MEDICAL) + path
    try:
        with httpx.Client(timeout=90, trust_env=False, headers=headers(media)) as client:
            if files is not None:
                response = client.post(url, files=files, data=fields)
            elif payload is not None:
                response = client.post(url, json=payload)
            else:
                response = client.get(url)
            body = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, 'The connected service is unavailable. Please retry.') from None
    if not response.is_success or (not media and not body.get('ok')):
        status = response.status_code if response.status_code in (404,409,413,422,429) else 503
        if status == 404 and not media:
            raise HTTPException(409, 'Review expired. Reopen the source and check it again.')
        error = body.get('error') or {}
        message = error.get('message') if isinstance(error, dict) else None
        if not message and isinstance(body.get('detail'), str):
            message = body['detail']
        raise HTTPException(status, message or 'The engine could not complete the request.')
    return body if media else body['data']

def stream(path, byte_range, filename, download):
    request_headers = headers(True)
    if byte_range:
        request_headers['Range'] = byte_range
    client = httpx.Client(timeout=120, trust_env=False)
    try:
        response = client.send(client.build_request('GET', MEDIA + path, headers=request_headers), stream=True)
    except httpx.HTTPError:
        client.close()
        raise HTTPException(503, 'Media unavailable.') from None
    if response.status_code not in (200,206,416):
        response.close()
        client.close()
        raise HTTPException(response.status_code if response.status_code in (404,409,429) else 503, 'Media unavailable.')
    forwarded = {k:response.headers[k] for k in ('content-type','content-range','content-length','accept-ranges') if k in response.headers}
    forwarded['Content-Disposition'] = ('attachment' if download else 'inline') + f'; filename="{filename}"'
    def read():
        try:
            yield from response.iter_raw()
        finally:
            response.close()
            client.close()
    return StreamingResponse(read(), status_code=response.status_code, headers=forwarded)

def get_adapter_status():
    return {'mode':'real', 'medicalAiConfigured':bool(MEDICAL), 'mediaConfigured':bool(MEDIA), 'mockFactsEnabled':False}

