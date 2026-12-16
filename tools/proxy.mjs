// node tools/proxy.mjs [port] → 本地只读代理：把 /api/* 转发到 maas，并补 CORS 头
// 平台目前不带 Access-Control-Allow-Origin，浏览器直连会被拦；这个代理只在本机跑，不写库。
import http from 'node:http';

const PORT = Number(process.argv[2] || 8100);
const TARGET = 'https://maas.zhiruicx.com';
const ALLOW = process.env.ALLOW_ORIGIN || '*';

const server = http.createServer(async (req, res) => {
  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': ALLOW,
      'Access-Control-Allow-Headers': 'authorization,content-type',
      'Access-Control-Allow-Methods': 'GET,OPTIONS',
    });
    return res.end();
  }
  if (!req.url.startsWith('/api/')) { res.writeHead(404); return res.end('only /api/*'); }
  try {
    const up = await fetch(TARGET + req.url, {
      method: req.method,
      headers: { Authorization: req.headers.authorization || '' },
    });
    const body = Buffer.from(await up.arrayBuffer());
    res.writeHead(up.status, {
      'Content-Type': up.headers.get('content-type') || 'application/json',
      'Access-Control-Allow-Origin': ALLOW,
      'Cache-Control': 'no-store',
    });
    res.end(body);
  } catch (e) {
    res.writeHead(502, { 'Access-Control-Allow-Origin': ALLOW });
    res.end(JSON.stringify({ error: String(e.message) }));
  }
});
server.listen(PORT, '127.0.0.1', () => console.log(`proxy http://127.0.0.1:${PORT} -> ${TARGET} (只读 /api/*)`));
