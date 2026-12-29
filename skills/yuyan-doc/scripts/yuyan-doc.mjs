#!/usr/bin/env node
import { parseArgs } from 'node:util';
import { openAsBlob, createWriteStream } from 'node:fs';
import { stat, rm, lstat } from 'node:fs/promises';
import { basename, resolve } from 'node:path';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import { connect, Failure, assert, input, jsonInput, outputFile, json, positiveID } from './runtime.mjs';
import { formatTools, applyPatch, select, walk, hash, canonical } from './document.mjs';

const help = `Yuyan 个人文档工具（需要 Node >=22；本命令不会自动安装依赖）。

node <skill>/scripts/yuyan-doc.mjs <command> [options]

doctor                              检查本地 schema 与服务连通性
schema [--node TYPE]                 查看实际节点/mark 属性定义
api --path PATH [--method GET]       调用既有 JSON API；PATH 相对于 api/
    [--input body.json] [--confirm]  允许的写入端点见 references/api.md
read --doc ID_OR_URL [--out snapshot.json]
    [--scope full|outline|node|section|keyword] [--path 2/0] [--keyword TEXT]
    [--format json|markdown]        快照始终包含完整原始 JSON
validate --input FILE [--format json|markdown] [--out content.json]
calendar --input FILE --format string|json [--out FILE]
                                   在单个日历节点与便携字符串间互转；仅本地运行
create --book ID [--title TITLE] [--parent ID] [--kind doc|group]
    [--input FILE --format json|markdown | --template ID [--work-month YYYY-MM]] [--out snapshot.json]
edit --snapshot FILE --patch FILE [--out next-snapshot.json]
drawing --input spec.json --out NEW_DIRECTORY  用本地引擎生成绘图；不写入生产服务
upload --input FILE [--kind image|attachment|drawing] [--name NAME]
download --src /assets/...|/attachments/...|/drawings/ID/file|preview --out FILE
export --doc ID_OR_URL --out NEW_DIRECTORY
preview-setup                       准备缓存的本地预览构建（不安装依赖）
preview --snapshot FILE --out NEW_DIRECTORY
    [--scope section --path 3] [--viewport 1280x900,375x667] [--full-page]
    [--media-map FILE] [--media-dir DIRECTORY] [--offline]
    [--browser webkit|chromium] [--theme light|dark]

通用选项：--repo PATH（默认 YUYAN_REPO、~/src/Yuyan 或 ~/ali/Yuyan）
          --ssh ALIAS（默认 YUYAN_SSH 或 vps；建立临时 SSH 隧道）
          --server URL（YUYAN_SERVER；绕过 SSH，适合隔离实例）
          --public-url URL（YUYAN_PUBLIC_URL；用于生成文档链接）
          --cookie-file FILE（可选单行 Cookie 请求头；切勿打印）
          --timeout MS（默认 120000；0 表示不设总超时）
                       预览默认 45000，构建准备 180000，绘图 60000；均须在 1000–600000 之间
          --dry-run（执行校验并预览写入请求，不实际发送写入；create --template 与 edit 会先做只读 GET）
          --confirm（仅在用户明确要求删除/恢复/解散/提取/转换后传入）
除 upload/snapshot 外，FILE 可传 - 从标准输入读取。输出文件必须尚不存在。
补丁支持 text、attrs、replace、splice；详见 references/editing.md。
成功时在 stdout 输出 JSON；失败时在 stderr 输出 JSON 并以非零状态码退出。切勿盲目重试写操作。
`;
const strings = ['repo', 'ssh', 'server', 'public-url', 'cookie-file', 'timeout', 'node', 'path', 'method', 'input', 'doc', 'out', 'scope', 'keyword', 'format', 'book', 'title', 'parent', 'kind', 'template', 'work-month', 'snapshot', 'patch', 'name', 'src', 'viewport', 'media-map', 'media-dir', 'browser', 'theme'];
let parsed;
try { parsed = parseArgs({ options: Object.fromEntries([...strings.map(key => [key, { type: 'string' }]), ...['help', 'dry-run', 'confirm', 'offline', 'full-page'].map(key => [key, { type: 'boolean' }])]), allowPositionals: true }); }
catch (error) { console.error(json({ ok: false, error: { code: 'invalid_arguments', message: error.message } }).trimEnd()); process.exit(2); }
const o = parsed.values, command = parsed.positionals[0];
let client, receipt;
const tools = () => formatTools(o.repo);
const service = async () => client ??= await connect(o);
const snapshot = (doc) => ({ kind: 'yuyan-doc-snapshot', version: 1, source: client.source, document: doc, hash: hash(doc) });
const saveSnapshot = async doc => o.out ? outputFile(o.out, json(snapshot(doc))) : undefined;
const baseline = doc => ({ id: doc.id, bookId: doc.bookId, parentId: doc.parentId, kind: doc.kind, title: doc.title, revision: doc.revision, content: doc.content });
const contentKey = (doc, fmt) => hash({ title: doc.title, content: fmt.schema.nodeFromJSON(doc.content).toJSON() });

async function contentInput(fmt) {
  if (!o.input) return { type: 'doc', content: [{ type: 'paragraph' }] };
  assert(!o.format || ['json', 'markdown'].includes(o.format), 'format must be json or markdown.');
  const data = await input(o.input);
  const content = o.format === 'markdown' ? fmt.fromMarkdown(data) : JSON.parse(data);
  fmt.validate(content); return content;
}
async function verifyDoc(id, intended, fmt) {
  const actual = await client.request(`api/docs/${id}`);
  assert(contentKey(actual, fmt) === contentKey(intended, fmt), 'Saved content differs from the expected result. Read the current document before editing again.', 'verification_failed');
  return actual;
}
async function checkMedia(content) {
  for (const { node } of walk(content)) if (node.type === 'drawing') await client.request(`api/drawings/${node.attrs.src.split('/').pop()}`);
  const media = new Set(walk(content).filter(e => ['image', 'attachment'].includes(e.node.type)).map(e => e.node.attrs.src));
  for (const src of media) await client.request(src.slice(1), { method: 'HEAD', raw: true });
}

async function exportMedia(content, publicBase) {
  const resources = new Map(), links = new Map(), drawings = new Map();
  function add(href, name) {
    if (typeof href !== 'string') return;
    let url; try { url = new URL(href, publicBase); } catch { return; }
    if (url.origin !== publicBase.origin) return;
    const path = url.pathname.startsWith(publicBase.pathname)
      ? '/' + url.pathname.slice(publicBase.pathname.length) : url.pathname;
    const drawing = /^\/drawings\/([0-9a-f]{32})(?:\/(file|preview))?$/.exec(path);
    if (drawing) {
      const src = '/drawings/' + drawing[1], refs = drawings.get(src) || [];
      refs.push({ href, preview: drawing[2] === 'preview', hash: url.hash }); drawings.set(src, refs); return;
    }
    const match = /^\/(assets\/[0-9a-f]{32}\.(?:png|jpg|gif|webp|bmp)|attachments\/[0-9a-f]{32})(?:\/content)?$/.exec(path);
    if (!match) return;
    const src = '/' + match[1];
    let resource = resources.get(src);
    if (!resource) {
      // 即使包含超长 Unicode 附件名，也将其限制在常见文件系统单段文件名长度上限内。
      let label = basename((name || url.searchParams.get('name') || 'attachment').replaceAll('\\', '/')).replace(/[^\p{L}\p{N}._-]/gu, '_');
      const extension = /\.[a-zA-Z0-9]{1,12}$/.exec(label)?.[0] ?? '';
      let stem = extension ? label.slice(0, -extension.length) : label;
      while (Buffer.byteLength(stem + extension) > 180) stem = Array.from(stem).slice(0, -1).join('');
      label = stem + extension;
      resource = { src, path: `attachments/${basename(src)}${src.startsWith('/attachments/') ? '-' + (label || 'attachment') : ''}` };
      resources.set(src, resource);
    }
    links.set(href, resource.path + url.hash);
  }
  const entries = walk(content);
  // 同一文件同时以卡片和文本链接出现时，优先采用卡片元数据。
  for (const { node } of entries) if (['image', 'attachment'].includes(node.type)) add(node.attrs.src, node.attrs.name);
  for (const { node } of entries) for (const mark of node.marks ?? []) if (mark.type === 'link') add(mark.attrs?.href);
  for (const { node } of entries) if (node.type === 'drawing') add(node.attrs.src);
  for (const [src, refs] of drawings) {
    const id = src.split('/').pop();
    const pkg = await client.request(`api/drawings/${id}`);
    const sourcePath = `attachments/${id}.yuyan.json`;
    resources.set(src, { src: src + '/file', path: sourcePath });
    const previewPath = `attachments/${id}.${pkg.preview.mime === 'image/png' ? 'png' : 'svg'}`;
    resources.set(src + '/preview', { src: src + '/preview', path: previewPath });
    for (const ref of refs) links.set(ref.href, (ref.preview ? previewPath : sourcePath) + ref.hash);
    for (const file of Object.values(pkg.files)) add(file.src);
  }
  return { resources: [...resources.values()], links };
}

async function api() {
  assert(o.path && !o.path.startsWith('/') && !o.path.split('?')[0].includes('..') && !o.path.split('?')[0].includes('%') && !o.path.includes('\\'), 'Use a relative API path, e.g. books/1/tree. Put query values in a URL-encoded query.');
  const method = (o.method || 'GET').toUpperCase();
  const route = o.path.split('?')[0];
  // 面向产品级操作的受限白名单入口；文档正文始终走经校验的专用命令。
  const read = /^(meta|books(?:\/\d+(?:\/tree)?)?|book-groups|recent|stats|titles|link-targets|search|trash|templates(?:\/[a-f0-9]{32})?|docs\/\d+(?:\/view|\/preview|\/backlinks|\/versions|\/recent-changes)?|versions\/\d+(?:\/view)?|attachments\/[a-f0-9]{32}\/preview|drawings\/[a-f0-9]{32})$/;
  const writes = {
    POST: /^(books|templates|docs\/batch|docs\/\d+\/(move|dissolve|extract|restore|snapshot)|books\/\d+\/(restore|to-group)|versions\/\d+\/restore)$/,
    PATCH: /^(books\/\d+|templates\/[a-f0-9]{32})$/,
    PUT: /^(books\/order|book-groups)$/,
    DELETE: /^(books\/\d+|docs\/\d+|templates\/[a-f0-9]{32}|trash(?:\/(?:books|docs)\/\d+)?)$/,
  };
  assert(method === 'GET' ? read.test(route) : writes[method]?.test(route), 'Unsupported API operation. Use create/edit for document content and title.');
  assert(method !== 'GET' || !o.input, 'GET does not accept a body.');
  const body = o.input ? await jsonInput(o.input) : undefined;
  if (method === 'POST' && route === 'templates') { const fmt = await tools(); fmt.validate(body?.content); }
  if ((route === 'book-groups' && method === 'PUT') || (/^templates\//.test(route) && method !== 'GET') || /^versions\/\d+\/restore$/.test(route)) {
    assert(Number.isSafeInteger(body?.baseRevision) && body.baseRevision >= 0, 'This operation requires the current baseRevision.');
  }
  if (/^docs\/\d+\/(dissolve|extract)$/.test(route)) {
    assert(Number.isSafeInteger(body?.bookId) && body.bookId > 0 && Object.hasOwn(body, 'parentId') && (body.parentId === null || (Number.isSafeInteger(body.parentId) && body.parentId > 0)) && Array.isArray(body.childIds) && body.childIds.every(id => Number.isSafeInteger(id) && id > 0), 'Dissolving/extracting a group requires its current bookId, parentId, and ordered direct childIds (an empty array for an empty group).');
    if (route.endsWith('/extract')) assert(typeof body.title === 'string' && body.title.trim() !== '' && new Set(body.childIds).size === body.childIds.length, 'Extracting a group also requires its current title and unique childIds.');
  }
  if (/^books\/\d+\/to-group$/.test(route)) {
    assert(typeof body?.name === 'string' && body.name.trim() !== '' && Number.isSafeInteger(body.targetBookId) && body.targetBookId > 0 && body.targetBookId !== Number(route.split('/')[1]) && Array.isArray(body.rootIds) && body.rootIds.every(id => Number.isSafeInteger(id) && id > 0) && new Set(body.rootIds).size === body.rootIds.length, 'Converting a book requires its current name, another targetBookId, and ordered unique live rootIds (an empty array for an empty book).');
  }
  const destructive = method === 'DELETE' || /\/(restore|dissolve|extract|to-group)$/.test(route) || (route === 'docs/batch' && body?.action === 'trash');
  if (destructive && !o['dry-run']) assert(o.confirm, 'Deletion/restoration/dissolution/extraction/conversion requires an explicit user request; then pass --confirm.', 'confirmation_required');
  if (o['dry-run']) return { dryRun: true, method, path: o.path, body };
  await service();
  if (method === 'POST' && route === 'templates') await checkMedia(body.content);
  const data = await client.request(`api/${o.path}`, { method, body });
  if (method !== 'GET') receipt = { method, path: o.path, response: data };
  return { data, ...(method !== 'GET' ? { hint: 'Read the affected list or tree once to verify the requested result.' } : {}) };
}

async function main() {
  if (o.help || !command) { console.log(help); return; }
  assert(parsed.positionals.length === 1, 'Unexpected positional arguments.');
  assert(!o['dry-run'] || ['api', 'create', 'edit', 'upload'].includes(command), '--dry-run applies to api, create, edit and upload.');
  if (o.out) {
    let exists = false;
    try { await lstat(o.out); exists = true; } catch (error) { if (error.code !== 'ENOENT') throw error; }
    assert(!exists, 'Output already exists. Choose a new path; files are never overwritten.');
  }
  let result;
  if (command === 'preview' || command === 'preview-setup') result = await (await import('./preview.mjs')).previewCommand(o, command === 'preview-setup');
  else if (command === 'drawing') result = await (await import('./drawing.mjs')).generateCommand(o);
  else if (command === 'schema') result = (await tools()).describe(o.node);
  else if (command === 'calendar') {
    assert(o.input && ['string', 'json'].includes(o.format), 'calendar requires --input and output --format string|json.');
    const fmt = await tools(), data = await input(o.input);
    try {
      if (o.format === 'string') {
        const node = JSON.parse(data);
        assert(node?.type === 'calendar', 'Input must be one calendar node.');
        fmt.validate({ type: 'doc', content: [node] });
        const text = fmt.calendarTransfer.encodeCalendar({ ...fmt.schema.nodeFromJSON(node).attrs });
        result = o.out ? { file: await outputFile(o.out, text + '\n') } : { text };
      } else {
        const content = { type: 'calendar', attrs: fmt.calendarTransfer.decodeCalendar(data) };
        fmt.validate({ type: 'doc', content: [content] });
        result = o.out ? { file: await outputFile(o.out, json(content)) } : { content };
      }
    } catch (error) { throw new Failure('invalid_calendar', error.message); }
  }
  else if (command === 'validate') {
    assert(o.input, 'validate requires --input.');
    const fmt = await tools(), content = await contentInput(fmt);
    result = { valid: true, ...fmt.validate(content), ...(o.out ? { file: await outputFile(o.out, json(content)) } : {}), sourceRevision: fmt.revision };
  } else if (command === 'doctor') {
    const fmt = await tools(); await service();
    const meta = await client.request('api/meta');
    result = { connected: true, schemaVersion: meta.schemaVersion, sourceRevision: fmt.revision, nodeTypes: Object.keys(fmt.schema.nodes), markTypes: Object.keys(fmt.schema.marks) };
  } else if (command === 'api') result = await api();
  else if (command === 'read') {
    const fmt = await tools(); await service();
    const id = client.docID(o.doc), doc = await client.request(`api/docs/${id}`);
    const selection = select(doc.content, o);
    if (o.format === 'markdown') {
      assert(!o.scope || o.scope === 'full', 'Markdown display supports full scope; use JSON for editing and precise paths.');
      selection.content = fmt.toMarkdown(doc.content);
    } else assert(!o.format || o.format === 'json', 'format must be json or markdown.');
    result = { id, title: doc.title, revision: doc.revision, url: client.docURL(id), ...selection, snapshot: await saveSnapshot(doc) };
  } else if (command === 'create') {
    const fmt = await tools();
    assert(!o.template || !o.input, 'Use either --template or --input.');
    assert(!o['work-month'] || o.template, '--work-month requires --template.');
    assert(!o['work-month'] || /^\d{4}-\d{2}$/.test(o['work-month']), '--work-month must be YYYY-MM.');
    assert(o.title?.trim() || (o.template && o['work-month']), 'create requires --title (or --template with --work-month).');
    const kind = o.kind || 'doc'; assert(['doc', 'group'].includes(kind), 'kind must be doc or group.');
    assert(kind !== 'group' || (!o.input && !o.template), 'Groups do not carry document content.');
    const body = { bookId: positiveID(o.book), parentId: o.parent ? positiveID(o.parent) : null, kind, title: (o.title || '').trim(), content: await contentInput(fmt) };
    if (o.template) {
      await service();
      const query = o['work-month'] ? `?workMonth=${encodeURIComponent(o['work-month'])}` : '';
      const tmpl = await client.request(`api/templates/${o.template}${query}`);
      body.content = tmpl.content;
      if (!body.title) body.title = (tmpl.generatedTitle || tmpl.name || '').trim();
    }
    assert(body.title, 'Document title must not be empty.');
    fmt.validate(body.content);
    if (o['dry-run']) result = { dryRun: true, body };
    else {
      await service(); await checkMedia(body.content);
      const created = await client.request('api/docs', { method: 'POST', body });
      receipt = { id: created.id, url: client.docURL(created.id), action: 'created' };
      const actual = await verifyDoc(created.id, body, fmt);
      result = { ...receipt, revision: actual.revision, verified: true, snapshot: await saveSnapshot(actual) };
    }
  } else if (command === 'edit') {
    const original = await jsonInput(o.snapshot), patch = await jsonInput(o.patch), fmt = await tools();
    assert(original.kind === 'yuyan-doc-snapshot' && original.version === 1 && original.hash === hash(original.document), 'Invalid or manually modified snapshot. Read the document again.');
    const doc = original.document;
    const desired = { title: patch.title === undefined ? doc.title : patch.title, content: applyPatch(doc.content, patch) };
    assert(typeof desired.title === 'string' && desired.title.trim(), 'Document title must not be empty.');
    desired.title = desired.title.trim(); fmt.validate(desired.content);
    await service(); assert(original.source === client.source, 'Snapshot belongs to another service. Use the same connection options.');
    const latest = await client.request(`api/docs/${doc.id}`);
    assert(canonical(baseline(latest)) === canonical(baseline(doc)), 'Document changed after this snapshot. Read it again and rebuild the patch.', 'conflict');
    if (contentKey(latest, fmt) === contentKey(desired, fmt)) result = { id: doc.id, revision: doc.revision, url: client.docURL(doc.id), unchanged: true, verified: true, ...(!o['dry-run'] ? { snapshot: await saveSnapshot(latest) } : {}) };
    else if (o['dry-run']) result = { dryRun: true, id: doc.id, baseRevision: doc.revision, operations: patch.operations.length, ...desired };
    else {
      await checkMedia(desired.content);
      const saved = await client.request(`api/docs/${doc.id}`, { method: 'PUT', body: { ...desired, baseRevision: doc.revision, sessionRevision: doc.revision } });
      receipt = { id: doc.id, revision: saved.revision, url: client.docURL(doc.id), action: 'saved' };
      const actual = await verifyDoc(doc.id, desired, fmt);
      await client.request(`api/docs/${doc.id}/snapshot`, { method: 'POST' });
      result = { ...receipt, verified: true, snapshot: await saveSnapshot(actual) };
    }
  } else if (command === 'upload' && o.kind === 'drawing') {
    if (!o['dry-run']) await service();
    result = await (await import('./drawing.mjs')).uploadDrawing(o, client);
    if (!o['dry-run']) receipt = { action: 'uploaded', node: result.node };
  } else if (command === 'upload') {
    assert(o.input && o.input !== '-', 'upload requires a real file path.');
    const file = resolve(o.input), info = await stat(file), kind = o.kind || 'image';
    assert(info.isFile() && ['image', 'attachment'].includes(kind), 'Expected a file and kind image or attachment.');
    assert(kind !== 'image' || (info.size > 0 && info.size <= 25 * 1024 ** 2), 'Images must be 1 byte–25 MiB; use attachment for larger files.');
    if (o['dry-run']) result = { dryRun: true, kind, name: o.name || basename(file), size: info.size };
    else {
      await service();
      const form = new FormData(); form.append('file', await openAsBlob(file), o.name || basename(file));
      const media = await client.request(`api/${kind === 'image' ? 'assets' : 'attachments'}`, { method: 'POST', body: form });
      const node = kind === 'image' ? { type: 'image', attrs: { src: media.url, alt: '', width: media.width, height: media.height, sourceWidth: media.width, sourceHeight: media.height } } : { type: 'attachment', attrs: { src: media.url, name: media.originalName, size: media.size, mime: media.mime } };
      result = { media, node, hint: 'Insert this node into a document/template. Unreferenced uploads are eligible for collection after one hour. Images are inline: put them in a paragraph or imageBoard.' };
    }
  } else if (command === 'download') {
    assert(/^\/(?:assets\/[0-9a-f]{32}\.(?:png|jpg|gif|webp|bmp)|attachments\/[0-9a-f]{32}(?:\/content)?|drawings\/[0-9a-f]{32}\/(?:file|preview))(?:\?name=[^#]*)?$/.test(o.src ?? ''), 'Use an existing app-relative media URL.');
    assert(o.out, 'download requires --out.'); await service();
    const response = await client.request(o.src.slice(1), { raw: true });
    const target = resolve(o.out), stream = createWriteStream(target, { flags: 'wx', mode: 0o600 });
    let opened = false; stream.on('open', () => { opened = true; });
    try { await pipeline(Readable.fromWeb(response.body), stream); } catch (error) { if (opened) await rm(target, { force: true }); throw error; }
    result = { file: target, bytes: (await stat(target)).size };
  } else if (command === 'export') {
    assert(o.out, 'export requires a new output directory.');
    const fmt = await tools(); await service();
    const id = client.docID(o.doc), doc = await client.request(`api/docs/${id}`), directory = resolve(o.out);
    fmt.validate(doc.content);
    const { mkdir } = await import('node:fs/promises');
    await mkdir(directory, { mode: 0o700 });
    const { resources, links } = await exportMedia(doc.content, client.publicBase);
    if (resources.length) await mkdir(`${directory}/attachments`, { mode: 0o700 });
    for (const { src, path } of resources) {
      const response = await client.request(src.slice(1), { raw: true });
      await pipeline(Readable.fromWeb(response.body), createWriteStream(`${directory}/${path}`, { flags: 'wx', mode: 0o600 }));
    }
    const markdown = fmt.toMarkdown(doc.content, { drawingSrc: src => links.get(src) ?? src, imageSrc: src => links.get(src) ?? src, attachmentSrc: src => links.get(src) ?? src, linkHref: href => links.get(href) ?? (href.startsWith('/docs/') ? new URL(href.slice(1), client.publicBase).href : href) });
    await outputFile(`${directory}/document.md`, markdown);
    await outputFile(`${directory}/document.json`, json({ title: doc.title, content: doc.content }));
    result = { directory, id, mediaCount: resources.length, hint: 'document.json retains native formatting; document.md plus attachments is portable. This is a single-document export, not a backup of history or templates.' };
  } else throw new Failure('invalid_command', `Unknown command ${command}. Use --help.`);
  console.log(json({ ok: true, ...result }).trimEnd());
}

try { await main(); }
catch (error) {
  console.error(json({ ok: false, error: { code: error.code || 'error', message: error.message, ...error.details }, ...(receipt ? { writeReceipt: receipt, hint: 'The write succeeded before a later step failed. Inspect the target; do not repeat create/edit blindly.' } : {}) }).trimEnd());
  process.exitCode = 1;
} finally { client?.close(); }
