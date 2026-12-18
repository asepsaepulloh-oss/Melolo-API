import crypto from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import cors from 'cors';
import express from 'express';
import type { Request, Response } from 'express';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
app.use(cors());
app.use(express.json({ limit: '2mb' }));

interface SearchBook {
  series_id: string;
  title: string;
  last_chapter_index: string | number;
  thumb_url: string;
}

interface VideoDetailItem {
  duration: number;
  digged_count: number;
  video_id: string;
  chapter: string | number;
}

interface VideoUrls {
  backup_url: string;
  main_url: string;
}

interface RecommendationItem {
  drama_name: string;
  series_id: string;
}

class TMTReaderAPI {
  private readonly baseUrl = 'https://api.tmtreader.com';

  private readonly commonHeaders: Record<string, string> = {
    Accept: 'application/json; charset=utf-8,application/x-protobuf',
    'X-Xs-From-Web': 'false',
    'Age-Range': '8',
    'Sdk-Version': '2',
    'Passport-Sdk-Version': '50357',
    'X-Vc-Bdturing-Sdk-Version': '2.2.1.i18n',
    'User-Agent':
      'com.worldance.drama/49819 (Linux; U; Android 9; in; SM-N976N; Build/QP1A.190711.020;tt-ok/3.12.13.17)',
  };

  private readonly commonParams: Record<string, string> = {
    iid: '7549249992780367617',
    device_id: '6944790948585719298',
    ac: 'wifi',
    channel: 'gp',
    aid: '645713',
    app_name: 'Melolo',
    version_code: '49819',
    version_name: '4.9.8',
    device_platform: 'android',
    os: 'android',
    ssmix: 'a',
    device_type: 'SM-N976N',
    device_brand: 'samsung',
    language: 'in',
    os_api: '28',
    os_version: '9',
    openudid: '707e4ef289dcc394',
    manifest_version_code: '49819',
    resolution: '900*1600',
    dpi: '320',
    update_version_code: '49819',
    current_region: 'ID',
    carrier_region: 'ID',
    app_language: 'id',
    sys_language: 'in',
    app_region: 'ID',
    sys_region: 'ID',
    mcc_mnc: '46002',
    carrier_region_v2: '460',
    user_language: 'id',
    time_zone: 'Asia/Bangkok',
    ui_language: 'in',
    cdid: 'a854d5a9-b6cd-4de7-9c43-8310f5bf513c',
  };

  private generateRticket(): string {
    // Matches Python str(int(uuid.uuid1().int >> 64))
    const ts = BigInt(Date.now()) * 10000n + 122192928000000000n;
    const timeLow = ts & 0xffffffffn;
    const timeMid = (ts >> 32n) & 0xffffn;
    const timeHiVersion = ((ts >> 48n) & 0x0fffn) | 0x1000n;
    const high64 = (timeLow << 32n) | (timeMid << 16n) | timeHiVersion;
    return high64.toString();
  }

  private preparePostBody(payload: Record<string, unknown>): {
    body: string;
    xSsStub: string;
  } {
    const body = JSON.stringify(payload);
    const xSsStub = crypto
      .createHash('md5')
      .update(Buffer.from(body, 'utf8'))
      .digest('hex')
      .toUpperCase();
    return { body, xSsStub };
  }

  private buildUrl(pathname: string, params: Record<string, string>): string {
    const url = new URL(pathname, this.baseUrl);
    for (const [key, value] of Object.entries(params)) {
      url.searchParams.set(key, value);
    }
    return url.toString();
  }

  async searchNovels(
    query: string,
    offset = '0',
    limit = '10'
  ): Promise<{ status_code: number; books: SearchBook[] }> {
    const params: Record<string, string> = {
      ...this.commonParams,
      search_source_id: 'clks###',
      IsFetchDebug: 'false',
      offset,
      cancel_search_category_enhance: 'false',
      query,
      limit,
      search_id: '',
      _rticket: this.generateRticket(),
    };

    const url = this.buildUrl('/i18n_novel/search/page/v1/', params);
    const response = await fetch(url, {
      method: 'GET',
      headers: { ...this.commonHeaders },
      signal: AbortSignal.timeout(15000),
    });

    if (response.status !== 200) {
      return { status_code: response.status, books: [] };
    }

    const jsonData = (await response.json()) as Record<string, unknown>;
    const books = this.extractBooksFromSearch(jsonData);
    return { status_code: response.status, books };
  }

  private extractBooksFromSearch(jsonData: Record<string, unknown>): SearchBook[] {
    const books: SearchBook[] = [];
    const data = (jsonData.data ?? {}) as Record<string, unknown>;
    const searchData = Array.isArray(data.search_data) ? data.search_data : [];

    for (const item of searchData) {
      const itemObj = (item ?? {}) as Record<string, unknown>;
      const itemBooks = Array.isArray(itemObj.books) ? itemObj.books : [];
      for (const book of itemBooks) {
        const b = (book ?? {}) as Record<string, unknown>;
        books.push({
          series_id: String(b.book_id ?? ''),
          title: String(b.book_name ?? ''),
          last_chapter_index:
            typeof b.last_chapter_index === 'number' || typeof b.last_chapter_index === 'string'
              ? b.last_chapter_index
              : '',
          thumb_url: String(b.thumb_url ?? ''),
        });
      }
    }

    return books;
  }

  async getVideoDetails(
    seriesId: string
  ): Promise<{ status_code: number; videos: VideoDetailItem[] }> {
    const payload = {
      biz_param: {
        detail_page_version: 0,
        from_video_id: '',
        need_all_video_definition: false,
        need_mp4_align: false,
        source: 4,
        use_os_player: false,
        video_id_type: 1,
      },
      series_id: seriesId,
    };

    const { body, xSsStub } = this.preparePostBody(payload);
    const headers: Record<string, string> = {
      ...this.commonHeaders,
      'X-Ss-Stub': xSsStub,
      'Content-Type': 'application/json; charset=utf-8',
    };
    const params: Record<string, string> = {
      ...this.commonParams,
      _rticket: this.generateRticket(),
    };

    const url = this.buildUrl('/novel/player/video_detail/v1/', params);
    const response = await fetch(url, {
      method: 'POST',
      headers,
      body,
      signal: AbortSignal.timeout(15000),
    });

    if (response.status !== 200) {
      return { status_code: response.status, videos: [] };
    }

    const jsonData = (await response.json()) as Record<string, unknown>;
    const videos = this.extractVideosFromDetails(jsonData);
    return { status_code: response.status, videos };
  }

  private extractVideosFromDetails(jsonData: Record<string, unknown>): VideoDetailItem[] {
    const videos: VideoDetailItem[] = [];
    const data = (jsonData.data ?? {}) as Record<string, unknown>;
    const videoData = (data.video_data ?? {}) as Record<string, unknown>;
    const videoList = Array.isArray(videoData.video_list) ? videoData.video_list : [];

    for (const video of videoList) {
      const v = (video ?? {}) as Record<string, unknown>;
      videos.push({
        duration: typeof v.duration === 'number' ? v.duration : Number(v.duration ?? 0),
        digged_count:
          typeof v.digged_count === 'number' ? v.digged_count : Number(v.digged_count ?? 0),
        video_id: String(v.vid ?? ''),
        chapter:
          typeof v.vid_index === 'number' || typeof v.vid_index === 'string' ? v.vid_index : '',
      });
    }

    return videos;
  }

  async getVideoModel(videoId: string): Promise<{
    status_code: number;
    video_urls: VideoUrls | Record<string, never>;
    error?: string;
    debug_raw?: Record<string, unknown>;
  }> {
    const payload = {
      biz_param: {
        detail_page_version: 0,
        device_level: 3,
        from_video_id: '',
        need_all_video_definition: true,
        need_mp4_align: false,
        source: 4,
        use_os_player: false,
        video_id_type: 0,
        video_platform: 3,
      },
      video_id: videoId,
    };

    const { body, xSsStub } = this.preparePostBody(payload);
    const headers: Record<string, string> = {
      ...this.commonHeaders,
      'X-Ss-Stub': xSsStub,
      'Content-Type': 'application/json; charset=utf-8',
    };
    const params: Record<string, string> = {
      ...this.commonParams,
      _rticket: this.generateRticket(),
    };

    const url = this.buildUrl('/novel/player/video_model/v1/', params);
    const response = await fetch(url, {
      method: 'POST',
      headers,
      body,
      signal: AbortSignal.timeout(15000),
    });

    if (response.status !== 200) {
      return {
        status_code: response.status,
        video_urls: {},
        error: await response.text(),
      };
    }

    const jsonData = (await response.json()) as Record<string, unknown>;
    const videoUrls = this.extractVideoUrls(jsonData);

    const result: {
      status_code: number;
      video_urls: VideoUrls;
      debug_raw?: Record<string, unknown>;
    } = {
      status_code: response.status,
      video_urls: videoUrls,
    };

    if (!videoUrls.main_url && !videoUrls.backup_url) {
      result.debug_raw = jsonData;
    }

    return result;
  }

  private extractVideoUrls(jsonData: Record<string, unknown>): VideoUrls {
    const data = (jsonData.data ?? {}) as Record<string, unknown>;
    return {
      backup_url: String(data.backup_url ?? ''),
      main_url: String(data.main_url ?? ''),
    };
  }

  async getRecommendations(): Promise<{
    status_code: number;
    recommendations: RecommendationItem[];
  }> {
    const headers: Record<string, string> = {
      ...this.commonHeaders,
      'User-Agent':
        'com.worldance.drama/50018 (Linux; U; Android 9; en; ASUS_Z01QD; Build/PI;tt-ok/3.12.13.17)',
    };
    const params: Record<string, string> = {
      ...this.commonParams,
      from_scene: '0',
      iid: '7555696322994947858',
      device_id: '7555694633755166216',
      channel: 'gp',
      version_code: '50018',
      version_name: '5.0.0',
      device_type: 'ASUS_Z01QD',
      device_brand: 'Asus',
      language: 'in',
      os_api: '28',
      os_version: '9',
      openudid: 'e86253b3c442b20a',
      manifest_version_code: '50018',
      resolution: '900*1600',
      dpi: '300',
      update_version_code: '50018',
      current_region: 'ID',
      carrier_region: 'id',
      app_language: 'id',
      sys_language: 'in',
      app_region: 'ID',
      sys_region: 'ID',
      mcc_mnc: '51001',
      carrier_region_v2: '510',
      user_language: 'id',
      time_zone: 'Asia/Bangkok',
      ui_language: 'in',
      cdid: '69a17f9e-cbed-49b2-9523-4d5397905fdc',
      _rticket: this.generateRticket(),
    };

    const url = this.buildUrl('/i18n_novel/search/scroll_recommend/v1/', params);
    const response = await fetch(url, {
      method: 'GET',
      headers,
      signal: AbortSignal.timeout(15000),
    });

    if (response.status !== 200) {
      return { status_code: response.status, recommendations: [] };
    }

    const jsonData = (await response.json()) as Record<string, unknown>;
    const recommendations = this.extractRecommendations(jsonData);
    return { status_code: response.status, recommendations };
  }

  private extractRecommendations(jsonData: Record<string, unknown>): RecommendationItem[] {
    const recommendations: RecommendationItem[] = [];
    const data = (jsonData.data ?? {}) as Record<string, unknown>;
    const scrollWords = Array.isArray(data.scroll_words) ? data.scroll_words : [];
    const searchInfos = Array.isArray(data.search_infos) ? data.search_infos : [];

    const count = Math.min(scrollWords.length, searchInfos.length);
    for (let i = 0; i < count; i++) {
      const info = (searchInfos[i] ?? {}) as Record<string, unknown>;
      recommendations.push({
        drama_name: String(scrollWords[i] ?? ''),
        series_id: String(info.search_source_book_id ?? ''),
      });
    }

    return recommendations;
  }
}

const tmtApi = new TMTReaderAPI();

function isBlockedHost(hostname: string): boolean {
  const lower = hostname.toLowerCase();
  if (
    lower === 'localhost' ||
    lower === '0.0.0.0' ||
    lower === '::1' ||
    lower.endsWith('.local') ||
    lower.endsWith('.internal') ||
    lower === 'metadata.google.internal'
  ) {
    return true;
  }

  // Block private IPv4 ranges and link-local / cloud metadata IPs
  const ipv4Match = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(lower);
  if (ipv4Match) {
    const a = Number(ipv4Match[1]);
    const b = Number(ipv4Match[2]);
    if (
      a === 10 ||
      a === 127 ||
      a === 0 ||
      (a === 169 && b === 254) ||
      (a === 172 && b >= 16 && b <= 31) ||
      (a === 192 && b === 168)
    ) {
      return true;
    }
  }

  return false;
}

// Web Proxy v3 endpoint (/api/tools/web/proxy/v3?url=...)
app.all('/api/tools/web/proxy/v3', async (req: Request, res: Response) => {
  const rawUrl = typeof req.query.url === 'string' ? req.query.url.trim() : '';
  if (!rawUrl) {
    res.status(400).json({ error: 'url parameter is required' });
    return;
  }

  let targetUrl: URL;
  try {
    targetUrl = new URL(rawUrl);
  } catch {
    res.status(400).json({ error: 'Invalid url parameter' });
    return;
  }

  if (targetUrl.protocol !== 'http:' && targetUrl.protocol !== 'https:') {
    res.status(400).json({ error: 'Only http and https URLs are allowed' });
    return;
  }

  if (isBlockedHost(targetUrl.hostname)) {
    res.status(403).json({ error: 'Target host is not allowed' });
    return;
  }

  try {
    const upstreamBase = process.env.PROXY_UPSTREAM_URL?.trim();
    const fetchUrl = upstreamBase
      ? `${upstreamBase}${upstreamBase.includes('?') ? '&' : '?'}url=${encodeURIComponent(targetUrl.toString())}`
      : targetUrl.toString();

    const forwardHeaders: Record<string, string> = {
      'User-Agent':
        'Mozilla/5.0 (Linux; Android 9; SM-N976N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
    };

    const rangeHeader = req.headers.range;
    if (typeof rangeHeader === 'string') {
      forwardHeaders.Range = rangeHeader;
    }

    const method = req.method === 'POST' ? 'POST' : 'GET';
    const fetchInit: RequestInit = {
      method,
      headers: forwardHeaders,
      redirect: 'follow',
      signal: AbortSignal.timeout(20000),
    };

    if (method === 'POST' && req.body && Object.keys(req.body as object).length > 0) {
      forwardHeaders['Content-Type'] = 'application/json; charset=utf-8';
      fetchInit.body = JSON.stringify(req.body);
    }

    const upstreamRes = await fetch(fetchUrl, fetchInit);
    const contentType = upstreamRes.headers.get('content-type') || 'application/octet-stream';
    const contentLength = upstreamRes.headers.get('content-length');
    const acceptRanges = upstreamRes.headers.get('accept-ranges');
    const contentRange = upstreamRes.headers.get('content-range');

    res.status(upstreamRes.status);
    res.setHeader('Content-Type', contentType);
    if (contentLength) res.setHeader('Content-Length', contentLength);
    if (acceptRanges) res.setHeader('Accept-Ranges', acceptRanges);
    if (contentRange) res.setHeader('Content-Range', contentRange);
    res.setHeader('Cache-Control', 'public, max-age=300');

    const arrayBuffer = await upstreamRes.arrayBuffer();
    res.send(Buffer.from(arrayBuffer));
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Proxy request failed';
    res.status(502).json({ error: 'Proxy request failed', details: message });
  }
});

// Melolo API routes
app.get('/api/search', async (req: Request, res: Response) => {
  const query = typeof req.query.query === 'string' ? req.query.query : 'super keren';
  const offset = typeof req.query.offset === 'string' ? req.query.offset : '0';
  const limit = typeof req.query.limit === 'string' ? req.query.limit : '10';

  if (!query) {
    res.status(400).json({ error: 'Query parameter is required' });
    return;
  }

  try {
    const result = await tmtApi.searchNovels(query, offset, limit);
    res.json(result);
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Upstream request failed';
    res.status(502).json({ status_code: 502, books: [], error: message });
  }
});

app.get('/api/video-details', async (req: Request, res: Response) => {
  const seriesId = typeof req.query.series_id === 'string' ? req.query.series_id : '';

  if (!seriesId) {
    res.status(400).json({ error: 'series_id parameter is required' });
    return;
  }

  try {
    const result = await tmtApi.getVideoDetails(seriesId);
    res.json(result);
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Upstream request failed';
    res.status(502).json({ status_code: 502, videos: [], error: message });
  }
});

app.get('/api/video-model', async (req: Request, res: Response) => {
  const videoId = typeof req.query.video_id === 'string' ? req.query.video_id : '';

  if (!videoId) {
    res.status(400).json({ error: 'video_id parameter is required' });
    return;
  }

  try {
    const result = await tmtApi.getVideoModel(videoId);
    res.json(result);
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Upstream request failed';
    res.status(502).json({ status_code: 502, video_urls: {}, error: message });
  }
});

app.get('/api/recommend', async (_req: Request, res: Response) => {
  try {
    const result = await tmtApi.getRecommendations();
    res.json(result);
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Upstream request failed';
    res.status(502).json({ status_code: 502, recommendations: [], error: message });
  }
});

// Static HTML routes matching vercel.json
app.get(['/', '/index.html'], (_req: Request, res: Response) => {
  res.sendFile(path.join(__dirname, 'index.html'));
});

app.get(['/film', '/film.html'], (_req: Request, res: Response) => {
  res.sendFile(path.join(__dirname, 'film.html'));
});

const PORT = Number(process.env.PORT) || 3000;
app.listen(PORT, '0.0.0.0', () => {
  console.log(`Melolo API server running on http://0.0.0.0:${PORT}`);
});
