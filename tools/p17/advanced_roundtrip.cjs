"use strict";
// Extensão P17: árvore e máscara em uma fixture conhecida, sem imagem de artista real.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const { initializeCanvas, readPsd, writePsdBuffer } = require("ag-psd");
initializeCanvas(
    () => { throw new Error("Somente buffers de imagem no piloto."); },
    (width, height) => ({width, height, data: new Uint8ClampedArray(width * height * 4)})
);
const root = process.argv[2];
if (!root) throw new Error("Uso: node advanced_roundtrip.cjs pasta-saida");
fs.mkdirSync(root, {recursive:true});

function pixels(width, height, seed, grayscale=false) {
    const data = new Uint8ClampedArray(width * height * 4);
    for (let i=0; i<width*height; i++) {
        const v = (i*53 + seed) % 256;
        data.set(grayscale ? [v,v,v,255] : [v,(v+79)%256,(v+123)%256,(i%3===0?128:255)], i*4);
    }
    return {width,height,data};
}
function layer(name,left,top,seed,options={}) {
    return {name,left,top,opacity: 127/255,blendMode:"normal",imageData:pixels(6,5,seed),...options};
}
function snapshot(layer) {
    const common = {
        name: layer.name, visible: !layer.hidden,
        opacity: Math.round((layer.opacity ?? 1)*255),
        blend: layer.blendMode ?? "normal",
    };
    if (layer.children) {
        return { ...common, children: layer.children.map(snapshot) };
    }
    const image = layer.imageData;
    if (!image) throw new Error("Camada raster sem RGBA");
    const result = {...common, left:layer.left, top:layer.top,
        width:image.width, height:image.height, rgba:Buffer.from(image.data).toString("hex")};
    if (layer.mask) {
        const m = layer.mask;
        result.mask = {left:m.left,top:m.top,right:m.right,bottom:m.bottom,
            defaultColor:m.defaultColor ?? 0,
            width:m.imageData.width,height:m.imageData.height,
            rgba:Buffer.from(m.imageData.data).toString("hex")};
    }
    return result;
}
const doc = {width:40,height:30,children:[
    layer("Fundo",-2,1,7,{mask:{left:1,top:2,right:4,bottom:5,defaultColor:0,imageData:pixels(3,3,12,true)}}),
    {name:"Cabeça🎭",opacity:1,blendMode:"normal",children:[
        layer("duplicada",7,3,19,{blendMode:"multiply"}),
        {name:"Boca",opacity:1,blendMode:"normal",hidden:true,children:[
            layer("lábio",10,12,41)
        ]},
        layer("duplicada",12,4,83,{blendMode:"screen"}),
    ]},
    layer("Brilho",35,24,97,{blendMode:"hue"}),
]};
function save(name, source) {
    const wanted = source.children.map(snapshot);
    const filename = path.join(root,name+".psd");
    fs.writeFileSync(filename, writePsdBuffer(source,{noBackground:true}));
    const observed = readPsd(fs.readFileSync(filename),{
        useImageData:true,skipThumbnail:true,skipCompositeImageData:true
    });
    const result = {case:name, expected:wanted, observed:observed.children.map(snapshot),
        width:observed.width,height:observed.height,exact:false};
    try {
        assert.equal(observed.width,source.width);
        assert.equal(observed.height,source.height);
        assert.deepEqual(result.observed,wanted);
        result.exact=true;
    } catch(error) { result.error=error.message; }
    return result;
}
// Separate normal-only control, preserving the original mixed-mode cases.
const normal = structuredClone(doc);
normal.children[1].children[0].blendMode = "normal";
normal.children[1].children[2].blendMode = "normal";
normal.children[2].blendMode = "normal";
const control = save("preview-normal", normal);
fs.writeFileSync(path.join(root,"preview-control.json"),JSON.stringify(control));
if (!control.exact) process.exitCode = 1;
const cases=[save("advanced-mask",doc)];
delete doc.children[0].mask;
cases.push(save("advanced-no-mask",doc));
fs.writeFileSync(path.join(root,"advanced-report.json"),JSON.stringify({cases},null,2));
console.log(cases.map(({case:c,exact})=>({case:c,exact})));
if(cases.some(c=>!c.exact)) process.exitCode=1;

// Fully overlapping opaque controls distinguish the three modes from Normal.
function swatch(name, left, blendMode, rgba) {
    return {name, left, top:0, opacity:1, blendMode,
        imageData:{width:rgba.length/4,height:1,data:new Uint8ClampedArray(rgba)}};
}
const blends = save("preview-blends", {width:3,height:1,children:[
    swatch("Base",0,"normal",[64,128,255,255, 64,128,255,255, 0,255,0,255]),
    swatch("Multiplicar",0,"multiply",[128,128,64,255]),
    swatch("Tela",1,"screen",[128,128,64,255]),
    swatch("Matiz",2,"hue",[255,0,0,255]),
]});
fs.writeFileSync(path.join(root,"blend-control.json"),JSON.stringify(blends));
if (!blends.exact) process.exitCode = 1;
