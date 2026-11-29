// Package the existing private blind renders for a client that receives one file at a time.
const fs = require('node:fs/promises');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { PNG } = require('pngjs');
const sharp = require('sharp');

async function sheet(before, after, destination) {
  const a = PNG.sync.read(before);
  const b = PNG.sync.read(after);
  if (a.width !== b.width || a.height !== b.height || a.gamma !== b.gamma)
    throw new Error('Incompatible paired render sizes or gamma');
  const headerHeight = 68, gap = 8, right = a.width + gap;
  const sheet = new PNG({ width: right + b.width, height: a.height + headerHeight });
  sheet.gamma = a.gamma;
  sheet.data.fill(255);
  const label = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${sheet.width}" height="${headerHeight}">
    <rect width="100%" height="100%" fill="#202529"/><g fill="#ffffff" font-family="Microsoft YaHei, sans-serif" font-size="32">
    <text x="24" y="46">修前</text><text x="${right + 24}" y="46">1 号</text></g></svg>`);
  const header = PNG.sync.read(await sharp(label).png().toBuffer());
  PNG.bitblt(header, sheet, 0, 0, header.width, header.height, 0, 0);
  PNG.bitblt(a, sheet, 0, 0, a.width, a.height, 0, headerHeight);
  PNG.bitblt(b, sheet, 0, 0, b.width, b.height, right, headerHeight);
  await fs.writeFile(destination, PNG.sync.write(sheet));
  const decoded = PNG.sync.read(await fs.readFile(destination));
  for (const [src, left] of [[a, 0], [b, right]]) {
    for (let y = 0; y < src.height; y++) {
      const start = 4 * (decoded.width * (y + headerHeight) + left);
      if (!decoded.data.subarray(start, start + src.width * 4).equals(
          src.data.subarray(y * src.width * 4, (y + 1) * src.width * 4)))
        throw new Error('Pixel mismatch in comparison PNG');
    }
  }
}

async function main() {
  const [renderDir, exportDir] = process.argv.slice(2);
  const pins = JSON.parse(await fs.readFile(path.join(__dirname, 'RESULTS.json'), 'utf8')).anonymous_delivered_geometry.files;
  let html = await fs.readFile(path.join(__dirname, 'compare.html'), 'utf8');
  const files = {};
  for (const [name, record] of Object.entries(pins)) {
    files[name] = await fs.readFile(path.join(renderDir, name));
    if (createHash('sha256').update(files[name]).digest('hex') !== record.sha256) throw new Error(name);
    const reference = 'src="' + name + '"';
    if (html.split(reference).length !== 2) throw new Error('Missing or duplicated source ' + name);
    html = html.replace(reference, 'src="data:image/png;base64,' + files[name].toString('base64') + '"');
  }
  await fs.mkdir(exportDir, { recursive: true });
  for (const [view, filename] of [['portrait', 'face.png'], ['target_angle', 'eyes.png']])
    await sheet(files[view + '_before.png'], files[view + '_1.png'], path.join(exportDir, filename));
  await fs.writeFile(path.join(exportDir, 'compare.html'), html);
  // Keep the already shared original URL usable with the very same single-file page.
  const pending = path.join(renderDir, 'compare.publishing.html');
  await fs.writeFile(pending, html, { flag: 'wx' });
  await fs.rename(pending, path.join(renderDir, 'compare.html'));
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
