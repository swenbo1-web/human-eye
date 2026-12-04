// Repackage the credited Three.js r169 Face Cap example for local geometric tests.
// Decode its original buffers. Keep the authored geometry, native keys, nodes and animations.
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const dir = "D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/expression_001";
const decoder = join(dir, "meshopt_decoder.module.mjs");
const source = readFileSync(join(dir, "facecap.glb"));
const sha = (data) => createHash("sha256").update(data).digest("hex");
if (sha(source) !== "6bfce6d0fcbb5839f5102b79733007859fef7c5df6d9eb49e2264542810b5f64" ||
    sha(readFileSync(decoder)) !== "01f48524f4bac6141eaba07e94cc36e7ee56f311796fa6117c159842941b0468") {
    throw new Error("Different asset or decoder");
}
const { MeshoptDecoder } = await import(pathToFileURL(decoder));
await MeshoptDecoder.ready;
const jsonEnd = 20 + source.readUInt32LE(12);
const gltf = JSON.parse(source.subarray(20, jsonEnd).toString("utf8"));
const bin = source.subarray(jsonEnd + 8);
const chunks = [];
let length = 0;
for (const view of gltf.bufferViews) {
    const spec = view.extensions?.EXT_meshopt_compression;
    let data;
    if (spec) {
        if (spec.buffer !== 0) throw new Error("Unexpected meshopt source");
        data = Buffer.alloc(spec.count * spec.byteStride);
        const start = spec.byteOffset ?? 0;
        MeshoptDecoder.decodeGltfBuffer(data, spec.count, spec.byteStride, bin.subarray(start, start + spec.byteLength),
                                        spec.mode, spec.filter ?? "NONE");
        delete view.extensions.EXT_meshopt_compression;
        if (!Object.keys(view.extensions).length) delete view.extensions;
    } else {
        if (view.buffer !== 0) throw new Error("Unknown source buffer");
        const start = view.byteOffset ?? 0;
        data = bin.subarray(start, start + view.byteLength);
    }
    if (data.length !== view.byteLength) throw new Error("Buffer length mismatch");
    view.buffer = 0;
    view.byteOffset = length;
    const padding = Buffer.alloc((4 - data.length % 4) % 4);
    chunks.push(data, padding);
    length += data.length + padding.length;
}
gltf.buffers = [{byteLength:length}];
for (const mesh of gltf.meshes) for (const prim of mesh.primitives) delete prim.material;
for (const key of ["images", "materials", "textures", "samplers"]) delete gltf[key];
for (const key of ["extensionsUsed", "extensionsRequired"]) {
    gltf[key] = gltf[key].filter(e => e !== "KHR_texture_basisu" && e !== "EXT_meshopt_compression");
}
const core = Buffer.from(JSON.stringify(gltf));
const jsonChunk = Buffer.concat([core, Buffer.alloc((4 - core.length % 4) % 4, 0x20)]);
const header = Buffer.alloc(20);
header.write("glTF", 0);
header.writeUInt32LE(2, 4);
header.writeUInt32LE(28 + jsonChunk.length + length, 8);
header.writeUInt32LE(jsonChunk.length, 12);
header.write("JSON", 16);
const binHead = Buffer.alloc(8);
binHead.writeUInt32LE(length);
binHead.write("BIN\0", 4, "binary");
const out = Buffer.concat([header,jsonChunk,binHead,...chunks]);
const dest = join(dir,"facecap_geometry.glb");
if (existsSync(dest)) {
    if (!out.equals(readFileSync(dest))) throw new Error("Existing conversion differs");
} else {
    writeFileSync(dest,out,{flag:"wx"});
}
console.log(sha(out), out.length);
