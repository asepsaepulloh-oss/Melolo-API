import hashlib
import json
import os
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import requests
from flask import Flask, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

DEFAULT_PROXY_URL = "https://www.wudysoft.my.id/api/tools/web/proxy/v3"


class TMTReaderAPI:
    def __init__(self, proxy_url: Optional[str] = None):
        self.base_url = "https://api.tmtreader.com"
        self.proxy_url = (proxy_url or os.environ.get("PROXY_URL") or DEFAULT_PROXY_URL).strip()
        self.common_headers = {
            "Accept": "application/json; charset=utf-8,application/x-protobuf",
            "X-Xs-From-Web": "false",
            "Age-Range": "8",
            "Sdk-Version": "2",
            "Passport-Sdk-Version": "50357",
            "X-Vc-Bdturing-Sdk-Version": "2.2.1.i18n",
            "User-Agent": "com.worldance.drama/49819 (Linux; U; Android 9; in; SM-N976N; Build/QP1A.190711.020;tt-ok/3.12.13.17)",
        }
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

    def _generate_rticket(self) -> str:
        """Generate a unique rticket."""
        return str(int(uuid.uuid1().int >> 64))

    def _prepare_post_body(self, payload: Dict[str, Any]) -> tuple[str, str]:
        """Serialize JSON payload and compute dynamic X-Ss-Stub (MD5 uppercase)."""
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
        """Route upstream API request through /api/tools/web/proxy/v3."""
        query_string = urlencode(params)
        target_url = f"{url}?{query_string}" if query_string else url
        forward_headers = {k: v for k, v in headers.items() if k.lower() != "host"}

        proxy_payload: Dict[str, Any] = {
            "url": target_url,
            "method": method.upper(),
            "headers": forward_headers,
        }
        if body is not None:
            proxy_payload["body"] = body

        return requests.post(self.proxy_url, json=proxy_payload, timeout=20)

    def search_novels(self, query: str, offset: str = "0", limit: str = "10") -> Dict[str, Any]:
        """Search novels based on query and return extracted book information."""
        url = f"{self.base_url}/i18n_novel/search/page/v1/"
        headers = self.common_headers.copy()
        params = self.common_params.copy()
        params.update({
            "search_source_id": "clks###",
            "IsFetchDebug": "false",
            "offset": offset,
            "cancel_search_category_enhance": "false",
            "query": query,
            "limit": limit,
            "search_id": "",
            "_rticket": self._generate_rticket(),
        })

        response = self._proxy_request("GET", url, headers=headers, params=params)

        if response.status_code != 200:
            return {"status_code": response.status_code, "books": []}

        json_data = response.json()
        books = self._extract_books_from_search(json_data)
        return {"status_code": response.status_code, "books": books}

    def _extract_books_from_search(self, json_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract book_id, book_name, last_chapter_index, and thumb_url from search response."""
        books = []
        search_data = json_data.get("data", {}).get("search_data", [])

        for item in search_data:
            item_books = item.get("books", [])
            for book in item_books:
                book_info = {
                    "series_id": book.get("book_id", ""),
                    "title": book.get("book_name", ""),
                    "last_chapter_index": book.get("last_chapter_index", ""),
                    "thumb_url": book.get("thumb_url", ""),
                }
                books.append(book_info)

        return books

    def get_video_details(self, series_id: str) -> Dict[str, Any]:
        """Get video details for a specific series and return extracted video information."""
        url = f"{self.base_url}/novel/player/video_detail/v1/"

        payload = {
            "biz_param": {
                "detail_page_version": 0,
                "from_video_id": "",
                "need_all_video_definition": False,
                "need_mp4_align": False,
                "source": 4,
                "use_os_player": False,
                "video_id_type": 1,
            },
            "series_id": series_id,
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
            return {"status_code": response.status_code, "videos": []}

        json_data = response.json()
        videos = self._extract_videos_from_details(json_data)
        return {"status_code": response.status_code, "videos": videos}

    def _extract_videos_from_details(self, json_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract duration, digged_count, vid, and vid_index from video details response."""
        videos = []
        video_list = json_data.get("data", {}).get("video_data", {}).get("video_list", [])

        for video in video_list:
            video_info = {
                "duration": video.get("duration", 0),
                "digged_count": video.get("digged_count", 0),
                "video_id": video.get("vid", ""),
                "chapter": video.get("vid_index", ""),
            }
            videos.append(video_info)

        return videos

    def get_video_model(self, video_id: str) -> Dict[str, Any]:
        """Get video model information and return extracted URL information."""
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

        json_data = response.json()
        video_urls = self._extract_video_urls(json_data)

        result: Dict[str, Any] = {
            "status_code": response.status_code,
            "video_urls": video_urls,
        }

        # Sementara: tampilkan respons mentah jika main_url & backup_url masih kosong
        if not video_urls.get("main_url") and not video_urls.get("backup_url"):
            result["debug_raw"] = json_data

        return result

    def _extract_video_urls(self, json_data: Dict[str, Any]) -> Dict[str, Any]:
        """Extract backup_url and main_url from video model response."""
        data = json_data.get("data", {})
        return {
            "backup_url": data.get("backup_url", ""),
            "main_url": data.get("main_url", ""),
        }

    def get_recommendations(self) -> Dict[str, Any]:
        """Get recommended novels and return extracted information."""
        url = f"{self.base_url}/i18n_novel/search/scroll_recommend/v1/"
        headers = self.common_headers.copy()
        headers.update({
            "User-Agent": "com.worldance.drama/50018 (Linux; U; Android 9; en; ASUS_Z01QD; Build/PI;tt-ok/3.12.13.17)",
        })
        params = self.common_params.copy()
        params.update({
            "from_scene": "0",
            "iid": "7555696322994947858",
            "device_id": "7555694633755166216",
            "channel": "gp",
            "version_code": "50018",
            "version_name": "5.0.0",
            "device_type": "ASUS_Z01QD",
            "device_brand": "Asus",
            "language": "in",
            "os_api": "28",
            "os_version": "9",
            "openudid": "e86253b3c442b20a",
            "manifest_version_code": "50018",
            "resolution": "900*1600",
            "dpi": "300",
            "update_version_code": "50018",
            "current_region": "ID",
            "carrier_region": "id",
            "app_language": "id",
            "sys_language": "in",
            "app_region": "ID",
            "sys_region": "ID",
            "mcc_mnc": "51001",
            "carrier_region_v2": "510",
            "user_language": "id",
            "time_zone": "Asia/Bangkok",
            "ui_language": "in",
            "cdid": "69a17f9e-cbed-49b2-9523-4d5397905fdc",
            "_rticket": self._generate_rticket(),
        })

        response = self._proxy_request("GET", url, headers=headers, params=params)
        if response.status_code != 200:
            return {"status_code": response.status_code, "recommendations": []}

        json_data = response.json()
        recommendations = self._extract_recommendations(json_data)
        return {"status_code": response.status_code, "recommendations": recommendations}

    def _extract_recommendations(self, json_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract scroll_words and search_source_book_id from recommendations response."""
        recommendations = []
        scroll_words = json_data.get("data", {}).get("scroll_words", [])
        search_infos = json_data.get("data", {}).get("search_infos", [])

        for word, info in zip(scroll_words, search_infos):
            recommendation = {
                "drama_name": word,
                "series_id": info.get("search_source_book_id", ""),
            }
            recommendations.append(recommendation)

        return recommendations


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
