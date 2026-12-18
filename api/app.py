iimport hashlib
import json
import os
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlencode, urlparse, urlunparse

import requests
from flask import Flask, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# GANTI DENGAN URL WORKER KAMU DI SINI
DEFAULT_PROXY_URL = "https://wandering-brook-c8aa.louiv-tempmail.workers.dev" 

def _normalize_proxy_url(raw_url: str) -> str:
    """Ensure PROXY_URL points to the root of your worker."""
    url = (raw_url or DEFAULT_PROXY_URL).strip()
    if not url:
        return DEFAULT_PROXY_URL
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    # Hapus path tambahan jika ada, biarkan root saja
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"

class TMTReaderAPI:
    def __init__(self, proxy_url: Optional[str] = None):
        self.base_url = "https://api.tmtreader.com"
        self.proxy_url = _normalize_proxy_url(
            proxy_url or os.environ.get("PROXY_URL") or DEFAULT_PROXY_URL
        )
        
        # Parameter device yang lebih konsisten
        self.common_params = {
            "iid": "7549249992780367617",
            "device_id": "6944790948585719298",
            "ac": "wifi",
            "channel": "gp",
            "aid": "645713",
            "app_name": "Melolo",
            "version_code": "49819",
            "version_name": "4.9.8",
            "device_platform": "android",
            "os": "android",
            "ssmix": "a",
            "device_type": "SM-N976N",
            "device_brand": "samsung",
            "language": "in",
            "os_api": "28",
            "os_version": "9",
            "openudid": "707e4ef289dcc394",
            "manifest_version_code": "49819",
            "resolution": "900*1600",
            "dpi": "320",
            "update_version_code": "49819",
            "current_region": "ID",
            "carrier_region": "ID",
            "app_language": "id",
            "sys_language": "in",
            "app_region": "ID",
            "sys_region": "ID",
            "mcc_mnc": "46002",
            "carrier_region_v2": "460",
            "user_language": "id",
            "time_zone": "Asia/Bangkok",
            "ui_language": "in",
            "cdid": "a854d5a9-b6cd-4de7-9c43-8310f5bf513c",
        }

        self.common_headers = {
            "Accept": "application/json; charset=utf-8,application/x-protobuf",
            "X-Xs-From-Web": "false",
            "User-Agent": "com.worldance.drama/49819 (Linux; U; Android 9; in; SM-N976N; Build/QP1A.190711.020;tt-ok/3.12.13.17)",
            "Content-Type": "application/json; charset=utf-8",
            "Host": "api.tmtreader.com",
        }

    def _generate_rticket(self) -> str:
        return str(int(uuid.uuid1().int >> 64))

    def _prepare_post_body(self, payload: Dict[str, Any]) -> tuple[str, str]:
        body_str = json.dumps(payload, separators=(",", ":"))
        x_ss_stub = hashlib.md5(body_str.encode("utf-8")).hexdigest().upper()
        return body_str, x_ss_stub

    def _proxy_request(
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        params: Dict[str, str],
        body: Optional[str] = None,
    ) -> requests.Response:
        method_upper = method.upper()
        query_string = urlencode(params)
        target_url = f"{url}?{query_string}" if query_string else url
        
        forward_headers = {k: v for k, v in headers.items()}
        
        proxy_payload: Dict[str, Any] = {
            "url": target_url,
            "method": method_upper,
            "headers": forward_headers,
        }
        if body is not None:
            proxy_payload["body"] = body

        try:
            response = requests.post(
                self.proxy_url,
                json=proxy_payload,
                headers={"Accept": "application/json"},
                timeout=20,
                allow_redirects=True,
            )
            
            # Cek apakah respons dari worker adalah JSON yang valid
            if response.status_code == 200:
                try:
                    data = response.json()
                    if "error" in data and "Hello World" not in str(data):
                         return response
                except ValueError:
                    pass
                return response
        except requests.RequestException as e:
            print(f"[DEBUG] Proxy Error: {e}")

        # Fallback ke direct jika proxy gagal total
        return self._direct_request(method_upper, url, headers, params, body)

    def _direct_request(
        self,
        method: str,
        url: str,
        headers: Dict[str, str],
        params: Dict[str, str],
        body: Optional[str] = None,
    ) -> requests.Response:
        direct_headers = headers.copy()
        if method.upper() == "POST":
            return requests.post(
                url,
                headers=direct_headers,
                params=params,
                data=(body or "").encode("utf-8"),
                timeout=15,
            )
        return requests.get(url, headers=direct_headers, params=params, timeout=15)

    def get_video_model(self, video_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/novel/player/video_model/v1/"

        payload = {
            "biz_param": {
                "detail_page_version": 0,
                "device_level": 3,
                "from_video_id": "",
                "need_all_video_definition": True,
                "need_mp4_align": False,
                "source": 4,
                "use_os_player": False,
                "video_id_type": 0,
                "video_platform": 3,
            },
            "series_id": "", 
            "video_id": video_id,
        }

        body_str, x_ss_stub = self._prepare_post_body(payload)

        headers = self.common_headers.copy()
        headers.update({
            "X-Ss-Stub": x_ss_stub,
            "Content-Type": "application/json; charset=utf-8",
        })
        params = self.common_params.copy()
        params["_rticket"] = self._generate_rticket()

        response = self._proxy_request("POST", url, headers=headers, params=params, body=body_str)

        if response.status_code != 200:
            return {"status_code": response.status_code, "video_urls": {}, "error": response.text}

        try:
            json_data = response.json()
        except ValueError:
            return {"status_code": 200, "video_urls": {}, "debug_raw": response.text}

        data_obj = json_data.get("data", {})
        return {
            "status_code": response.status_code,
            "video_urls": {
                "main_url": data_obj.get("main_url", ""),
                "backup_url": data_obj.get("backup_url", "")
            },
            "BaseResp": json_data.get("BaseResp", {})
        }

# Initialize TMTReaderAPI
tmt_api = TMTReaderAPI()


@app.route("/api/search", methods=["GET"])
def search_novels():
    """API endpoint to search novels."""
    query = request.args.get("query", default="super keren", type=str)
    offset = request.args.get("offset", default="0", type=str)
    limit = request.args.get("limit", default="10", type=str)

    if not query:
        return jsonify({"error": "Query parameter is required"}), 400

    try:
        result = tmt_api.search_novels(query=query, offset=offset, limit=limit)
        return jsonify(result)
    except requests.RequestException as exc:
        return jsonify({"status_code": 502, "books": [], "error": str(exc)}), 502


@app.route("/api/video-details", methods=["GET"])
def get_video_details():
    """API endpoint to get video details for a series."""
    series_id = request.args.get("series_id", type=str)

    if not series_id:
        return jsonify({"error": "series_id parameter is required"}), 400

    try:
        result = tmt_api.get_video_details(series_id=series_id)
        return jsonify(result)
    except requests.RequestException as exc:
        return jsonify({"status_code": 502, "videos": [], "error": str(exc)}), 502


@app.route("/api/video-model", methods=["GET"])
def get_video_model():
    """API endpoint to get video model information."""
    video_id = request.args.get("video_id", type=str)

    if not video_id:
        return jsonify({"error": "video_id parameter is required"}), 400

    try:
        result = tmt_api.get_video_model(video_id=video_id)
        return jsonify(result)
    except requests.RequestException as exc:
        return jsonify({"status_code": 502, "video_urls": {}, "error": str(exc)}), 502


@app.route("/api/recommend", methods=["GET"])
def get_recommendations():
    """API endpoint to get recommended novels."""
    try:
        result = tmt_api.get_recommendations()
        return jsonify(result)
    except requests.RequestException as exc:
        return jsonify({"status_code": 502, "recommendations": [], "error": str(exc)}), 502


if __name__ == "__main__":
    app.run(debug=True)
