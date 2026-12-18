import json
import re
from typing import Any, Dict, List
from urllib.parse import quote, unquote

import requests
from bs4 import BeautifulSoup
from flask import Flask, Response, jsonify, request, stream_with_context
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # Izinkan CORS agar bisa diakses dari frontend mana pun


class MeloloWebAPI:
    def __init__(self):
        self.base_url = "https://melolo.com"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,image/apng,*/*;q=0.8"
            ),
            "Referer": "https://melolo.com/",
        }

    def _clean_url(self, url: str) -> str:
        """Rapikan URL relatif atau yang ter-escape."""
        if not url:
            return ""
        url = url.replace("\\", "").strip()
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            return self.base_url + url
        return url

    def search_novels(self, query: str, offset: int = 0, limit: int = 10) -> Dict[str, Any]:
        """Search drama di melolo.com dan kembalikan format kompatibel (/api/search)."""
        try:
            url = f"{self.base_url}/search?q={quote(query)}"
            res = requests.get(url, headers=self.headers, timeout=15)
            if res.status_code != 200:
                return {"status_code": res.status_code, "books": []}

            soup = BeautifulSoup(res.text, "html.parser")
            books: List[Dict[str, Any]] = []

            for el in soup.select(".grid > div"):
                t = el.select_one("a.text-Title")
                if not t:
                    continue

                href = self._clean_url(t.get("href", ""))
                img = el.find("img")
                image = self._clean_url((img.get("src") or img.get("data-src")) if img else "")
                eps_el = el.select_one(".text-slate-500")
                episodes = eps_el.get_text(strip=True) if eps_el else ""

                books.append({
                    # series_id diisi URL penuh (atau path) agar bisa langsung dipakai di /api/video-details
                    "series_id": href,
                    "title": t.get_text(strip=True),
                    "last_chapter_index": episodes,
                    "thumb_url": image,
                })

            sliced = books[offset : offset + limit] if limit > 0 else books[offset:]
            return {"status_code": 200, "books": sliced}
        except Exception as e:
            print(f"[search_novels] Error: {e}")
            return {"status_code": 500, "books": [], "error": str(e)}

    def get_recommendations(self, limit: int = 10) -> Dict[str, Any]:
        """Ambil drama rekomendasi dari halaman utama melolo.com (/api/recommend)."""
        try:
            res = requests.get(self.base_url, headers=self.headers, timeout=15)
            if res.status_code != 200:
                return {"status_code": res.status_code, "recommendations": []}

            soup = BeautifulSoup(res.text, "html.parser")
            recommendations: List[Dict[str, Any]] = []
            seen = set()

            for el in soup.select("div.bg-white.rounded-xl, div.min-w-45"):
                t = el.select_one("a.text-Title")
                if not t:
                    continue

                href = self._clean_url(t.get("href", ""))
                if not href or href in seen:
                    continue
                seen.add(href)

                img = el.find("img")
                image = self._clean_url((img.get("src") or img.get("data-src")) if img else "")
                eps_el = el.select_one(".text-slate-500")
                episodes = eps_el.get_text(strip=True) if eps_el else "N/A"

                recommendations.append({
                    "title": t.get_text(strip=True),
                    "drama_name": t.get_text(strip=True),
                    "series_id": href,
                    "thumb_url": image,
                    "last_chapter_index": episodes,
                })

            return {"status_code": 200, "recommendations": recommendations[:limit]}
        except Exception as e:
            print(f"[get_recommendations] Error: {e}")
            return {"status_code": 500, "recommendations": [], "error": str(e)}

    def get_video_details(self, series_id: str) -> Dict[str, Any]:
        """Ambil daftar episode & URL video dari halaman detail drama (/api/video-details)."""
        try:
            url = self._clean_url(unquote(series_id))
            res = requests.get(url, headers=self.headers, timeout=15)
            if res.status_code != 200:
                return {"status_code": res.status_code, "videos": []}

            html = res.text
            title_match = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
            title = title_match.group(1).split("|")[0].strip() if title_match else "unknown"

            raw_episodes = []

            # Metode 1: Ambil dari JSON object episode_list
            m = re.search(r'\\"episode_list\\":(\[.*?\])', html)
            if m:
                try:
                    json_eps = json.loads(m.group(1).replace('\\"', '"'))
                    if isinstance(json_eps, list):
                        raw_episodes.extend(json_eps)
                except json.JSONDecodeError:
                    pass

            # Metode 2: Backup via Regex Global
            for match in re.finditer(r'"episode_id":(\d+),"url":"([^"]+)"', html):
                raw_episodes.append({
                    "episode_id": int(match.group(1)),
                    "url": match.group(2),
                })

            # Filter duplikat berdasarkan episode_id & urutkan
            unique_episodes: Dict[int, str] = {}
            for ep in raw_episodes:
                ep_id = ep.get("episode_id")
                ep_url = ep.get("url", "")
                if ep_id is None or not ep_url:
                    continue
                unique_episodes[int(ep_id)] = self._clean_url(ep_url)

            videos: List[Dict[str, Any]] = []
            for idx, ep_id in enumerate(sorted(unique_episodes.keys()), start=1):
                video_url = unique_episodes[ep_id]
                videos.append({
                    "duration": 0,
                    "digged_count": 0,
                    # video_id diisi URL stream langsung agar /api/video-model bisa mengembalikannya tanpa hit ulang
                    "video_id": video_url,
                    "chapter": idx,
                    "episode_id": ep_id,
                    "url": video_url,
                })

            return {"status_code": 200, "title": title, "videos": videos}
        except Exception as e:
            print(f"[get_video_details] Error: {e}")
            return {"status_code": 500, "videos": [], "error": str(e)}

    def get_video_model(self, video_id: str) -> Dict[str, Any]:
        """Kembalikan main_url & backup_url (/api/video-model)."""
        video_url = self._clean_url(unquote(video_id))
        if not video_url.startswith("http"):
            return {
                "status_code": 400,
                "video_urls": {"main_url": "", "backup_url": ""},
                "error": "video_id harus berupa URL video yang valid",
            }

        return {
            "status_code": 200,
            "video_urls": {
                "main_url": video_url,
                "backup_url": video_url,
            },
        }


melolo_api = MeloloWebAPI()


@app.route("/api/search", methods=["GET"])
def search_novels():
    query = request.args.get("query", default="cinta", type=str)
    offset = request.args.get("offset", default=0, type=int)
    limit = request.args.get("limit", default=10, type=int)

    if not query:
        return jsonify({"error": "Query parameter is required"}), 400

    return jsonify(melolo_api.search_novels(query=query, offset=offset, limit=limit))


@app.route("/api/video-details", methods=["GET"])
def get_video_details():
    series_id = request.args.get("series_id", type=str)

    if not series_id:
        return jsonify({"error": "series_id parameter is required"}), 400

    return jsonify(melolo_api.get_video_details(series_id=series_id))


@app.route("/api/video-model", methods=["GET"])
def get_video_model():
    video_id = request.args.get("video_id", type=str)

    if not video_id:
        return jsonify({"error": "video_id parameter is required"}), 400

    return jsonify(melolo_api.get_video_model(video_id=video_id))


@app.route("/api/recommend", methods=["GET"])
def get_recommendations():
    limit = request.args.get("limit", default=10, type=int)
    return jsonify(melolo_api.get_recommendations(limit=limit))


@app.route("/api/stream", methods=["GET"])
def stream_video():
    """Proxy streaming video opsional dengan dukungan Range request."""
    url = request.args.get("url", "").strip()
    if not url:
        return Response("No URL", status=400)

    video_url = unquote(url)
    stream_headers = dict(melolo_api.headers)

    range_header = request.headers.get("Range")
    if range_header:
        stream_headers["Range"] = range_header

    try:
        upstream = requests.get(
            video_url,
            headers=stream_headers,
            stream=True,
            timeout=30,
        )

        resp_headers = {
            "Content-Type": upstream.headers.get("Content-Type", "video/mp4"),
            "Accept-Ranges": "bytes",
        }
        if "Content-Length" in upstream.headers:
            resp_headers["Content-Length"] = upstream.headers["Content-Length"]
        if "Content-Range" in upstream.headers:
            resp_headers["Content-Range"] = upstream.headers["Content-Range"]

        def generate():
            for chunk in upstream.iter_content(chunk_size=64 * 1024):
                if chunk:
                    yield chunk

        return Response(
            stream_with_context(generate()),
            status=upstream.status_code,
            headers=resp_headers,
        )
    except Exception as e:
        print(f"[stream_video] Error: {e}")
        return Response(f"Stream Error: {e}", status=500)


if __name__ == "__main__":
    app.run(debug=True)
