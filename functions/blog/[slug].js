// Cloudflare Pages allows a limited number of files per site, so the blog's older articles are kept together in
// text files in /blog/archive/. This function answers for them. Every other page of the blog is a plain file.
//
// Each archive file holds complete pages, each one after a line "<!-- next article: slug -->". The name of the
// file comes from a hash of the slug. The same rules are in the publishing script that fills these files.

const mark = (slug) => `\n<!-- next article: ${slug} -->\n`;

function archiveFile(slug) {
    let hash = 0x811c9dc5; // FNV-1a, 32 bits
    for (let i = 0; i < slug.length; i++) hash = Math.imul(hash ^ slug.charCodeAt(i), 0x01000193) >>> 0;
    return (hash >>> 20).toString(16).padStart(3, "0"); // the first 12 bits: 4,096 files at most
}

export async function onRequest(context) {
    context.passThroughOnException();
    const { request, env, params } = context;
    const page = await context.next();
    if (page.status !== 404 || !["GET", "HEAD"].includes(request.method)) return page;

    const slug = params.slug.replace(/\.html$/, "");
    if (!/^[a-z0-9-]{1,80}$/.test(slug)) return page;
    const url = new URL(request.url);
    const file = await env.ASSETS.fetch(new URL(`/blog/archive/${archiveFile(slug)}.txt`, url));
    if (file.status !== 200) return page;
    const text = await file.text();
    const start = text.indexOf(mark(slug));
    if (start < 0) return page;

    if (params.slug !== slug) {
        // Plain files redirect from the .html address to the short one, so archived pages do too.
        url.pathname = `/blog/${slug}`;
        return Response.redirect(url, 308);
    }
    const from = start + mark(slug).length;
    const end = text.indexOf("\n<!-- next article: ", from);
    return new Response(text.slice(from, end < 0 ? undefined : end), {
        headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=0, must-revalidate" },
    });
}
