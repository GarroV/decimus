// Separate authenticated stand. No response caching or production credentials.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    url.hostname = env.ORIGIN_HOST;
    const upstream = new Request(url, request);
    upstream.headers.set('Host', env.ORIGIN_HOST);
    upstream.headers.set('X-Forwarded-Proto', 'https');
    const response = await env.EDGE.fetch(upstream);
    const headers = new Headers(response.headers);
    headers.set('Cache-Control', 'no-store');
    headers.set('X-Robots-Tag', 'noindex, nofollow');
    const redirect = headers.get('Location');
    if (redirect) headers.set('Location', redirect.replace(env.ORIGIN_HOST, new URL(request.url).hostname));
    return new Response(response.body, {status: response.status, headers});
  }
};
