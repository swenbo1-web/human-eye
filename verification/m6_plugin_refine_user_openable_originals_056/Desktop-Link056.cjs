'use strict';

// Recompute the path classification with the installed desktop modules
// without starting the app, opening a window, or mutating its package.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function sha(bytes) {
  return crypto.createHash('sha256').update(bytes).digest('hex');
}

function asarArchive(archive) {
  const fd = fs.openSync(archive, 'r');
  function read(length, offset) {
    const bytes = Buffer.alloc(length);
    assert.equal(fs.readSync(fd, bytes, 0, length, offset), length);
    return bytes;
  }
  const rawHeader = read(16, 0);
  const dataOffset = 8 + rawHeader.readUInt32LE(4);
  const root = JSON.parse(read(rawHeader.readUInt32LE(12), 16));
  return {
    get(member) {
      const entry = member.split('/').reduce((node, key) => node.files[key], root);
      const bytes = read(entry.size, dataOffset + Number(entry.offset));
      return {source: bytes.toString('utf8'), pin: {member, bytes: bytes.length, sha256: sha(bytes)}};
    },
    close() { fs.closeSync(fd); },
  };
}

function desktopModule(member, name, next, dependencies, parenthesized = true) {
  const start = member.source.indexOf(parenthesized ? name + ':(function(' : name + '(');
  const end = member.source.indexOf(',' + next + (parenthesized ? ':(function(' : '('), start);
  assert(start >= 0 && end > start);
  const raw = member.source.slice(start, end);
  const expression = parenthesized ? raw.slice(name.length + 1) : 'function' + raw.slice(name.length);
  const destination = {};
  const localRequire = key => {
    assert(Object.hasOwn(dependencies, key), 'unexpected installed-module dependency');
    return dependencies[key];
  };
  localRequire.j = '348410';
  localRequire.n = value => () => value;
  localRequire.d = (target, lazy, direct) => {
    for (const [key, get] of Object.entries(lazy)) Object.defineProperty(target, key, {get});
    Object.assign(target, direct);
  };
  vm.runInNewContext('(' + expression + ')(null, target, localRequire)', {
    target: destination, localRequire, URL,
  }, {timeout: 1000});
  return {exports: destination, pin: {module: name, ...member.pin, module_sha256: sha(raw)}};
}

const [archivePath, openedBaseline, output] = process.argv.slice(2);
const archive = asarArchive(archivePath);
let summary;
try {
  const packageAsset = stem => archive.get('webview/assets/async/' + stem);
  const core = packageAsset('992878.a005cf454b.js');
  const paths = desktopModule(packageAsset('976185.fc8eff3fa2.js'), 'ZIaK', 'dFF0', {}, false);
  const tokens = desktopModule(core, 'EULo', 'F5N3', {});
  // The query or fragment recognizer is never reached for the tested plain
  // absolute PNG paths. Any dependency call outside that input class fails.
  const unsupported = new Proxy({}, {get() { throw Error('untested path syntax'); }});
  const native = desktopModule(core, 'soyF', 'Rv71', {ZIaK: paths.exports, fDDa: unsupported});
  const classify = desktopModule(core, 'Klk8', 'mZuD', {
    zKw6: path, ZIaK: paths.exports, soyF: native.exports, rDNg: unsupported, bnxy: unsupported,
  });
  const markdown = packageAsset('400187.2ef54b8a93.js');
  const assistant = packageAsset('407859.5bc662e7bb.js');
  const routing = [
    [assistant, 'onFileLinkOpen:e2,openFileLinksInSidePanel:!0,'],
    [markdown, 'G.Bh,{conversationId:t,className:e,reference:a,label:c,tooltipText:l,cwd:n,hostId:u,'],
    [markdown, 'openInSidePanel:T,sandboxPath:v.startsWith'],
    [markdown, 'path:j,urlFragment:H,artifactNavigationTarget:p,line:B'],
  ].map(([member, literal]) => {
    const offset = Buffer.from(member.source).indexOf(literal);
    assert(offset >= 0, 'installed desktop syntax bridge changed');
    return {...member.pin, byte_offset: offset, probe: literal};
  });
  const baseline = JSON.parse(fs.readFileSync(openedBaseline, 'utf8'));
  const photos = baseline.slots.find(row => row.slot === 's06').preserved_private_originals;
  const opened = Object.entries(photos).flatMap(([role, row]) => {
    const original = row.source_artifact.path.replaceAll('\\', '/');
    const text = '[' + role + '](' + original + ')';
    if (row.markdown_link) {
      const controls = {
        product_exact: row.markdown_link,
        unwrapped_absolute: text,
        quoted_component: '[' + role + '](' + original.replace('-', '%2D') + ')',
      };
      return Object.entries(controls).map(([syntax, markdown]) => {
        const token = tokens.exports.C4(markdown)[0];
        let resolved = null, local = false, bytesMatch = false, error = null;
        try {
          resolved = token ? native.exports.cQ(token.path) : null;
          local = token ? classify.exports.SI(token.path) : false;
          bytesMatch = resolved !== null && sha(fs.readFileSync(resolved)) === row.source_artifact.sha256;
        } catch (problem) {
          error = String(problem.message);
        }
        return {role, syntax, markdown, extracted_path: token?.path, resolved, local, bytesMatch, error};
      });
    }
    const token = tokens.exports.C4(text)[0];
    assert.equal(token.path, original);
    assert.equal(classify.exports.SI(token.path), true);
    assert.equal(classify.exports.gt(token.path), true);
    const resolved = native.exports.cQ(token.path);
    assert.equal(resolved, original);
    assert.equal(paths.exports.cx(resolved), true);
    const bytes = fs.readFileSync(resolved);
    assert.equal(sha(bytes), row.source_artifact.sha256);
    assert.equal(bytes.length, row.source_artifact.bytes);
    assert.equal(tokens.exports.C4(original).length, 0);
    return {role, markdown: text, parsed_target: resolved, sha256: sha(bytes), bytes: bytes.length};
  });
  assert.equal(native.exports.cQ('https://example.invalid/portrait.png'), null);
  const supplied = opened.filter(row => row.syntax === 'product_exact');
  summary = {
    status: supplied.every(row => row.local && row.bytesMatch)
      ? 'pass_installed_client_local_path_and_file_open' : 'product_link_did_not_open',
    package_path: archivePath,
    module_pins: [paths.pin, tokens.pin, native.pin, classify.pin],
    assistant_routing_source: routing, opened,
    scope: 'Offline execution of installed link parsing and local path routines and source inspection of ordinary assistant rendering. Includes exact returned Markdown when provided.',
    live_app_render_observed: false, user_click_observed: false, model_replies_written: 0,
  };
} finally {
  archive.close();
}
fs.writeFileSync(output, JSON.stringify(summary, null, 2) + '\n', {flag: 'wx'});
