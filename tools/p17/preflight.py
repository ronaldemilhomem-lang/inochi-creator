"""P17: inspeção estrutural conservadora antes do leitor psd-d 0.6.3.

Valida ZIP de canais na comparação com hashes. Não chama o editor e não modifica a entrada. Não substitui
isolamento do decodificador. Só aceita como candidato o subconjunto RGB8 raster
conhecido; metadados não validados podem exigir revisão. SPDX-License-Identifier: BSD-2-Clause
Formato: https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from dataclasses import dataclass
import json
import os
from pathlib import Path
import struct
import sys
import zlib


class InvalidPSD(ValueError):
    pass


class OutOfScope(ValueError):
    pass


@dataclass(frozen=True)
class Limits:
    file_bytes: int = 512 * 1024 * 1024
    canvas_pixels: int = 64_000_000
    layer_pixels: int = 64_000_000
    layers: int = 4096


class Reader:
    """Cursor com limite de seção e sem alocar buffers a partir de comprimentos do arquivo."""

    def __init__(self, file, end: int):
        self.file, self.end = file, end

    @property
    def remaining(self):
        return self.end - self.file.tell()

    def need(self, n):
        if n < 0 or n > self.remaining:
            raise InvalidPSD(f"Campo excede a seção (offset {self.file.tell()}, tamanho {n}).")

    def read(self, n):
        self.need(n)
        data = self.file.read(n)
        if len(data) != n:
            raise InvalidPSD("Arquivo truncado durante a leitura.")
        return data

    def skip(self, n):
        self.need(n)
        self.file.seek(n, os.SEEK_CUR)

    def child(self, n):
        self.need(n)
        return Reader(self.file, self.file.tell() + n)

    def finish(self):
        self.skip(self.remaining)

    def num(self, code):
        return struct.unpack(">" + code, self.read(struct.calcsize(">" + code)))[0]

    def u8(self): return self.num("B")
    def u16(self): return self.num("H")
    def i16(self): return self.num("h")
    def u32(self): return self.num("I")
    def i32(self): return self.num("i")

    def pad_end(self, max_pad=1):
        if self.remaining and (self.remaining > max_pad or any(self.read(self.remaining))):
            raise InvalidPSD("Dados excedentes na seção de pixels/camadas.")


# Tabela do importador atual, não uma lista completa de modos do PSD.
BLENDS = {b"norm", b"mul ", b"scrn", b"over", b"dark", b"lite", b"div ", b"lddg",
          b"idiv", b"hLit", b"sLit", b"diff", b"smud", b"fsub", b"pass"}
# Metadados reconhecidos que não introduzem um tipo novo de camada.
METADATA = {b"luni", b"lyid", b"lsct", b"lsdk", b"lclr", b"clbl", b"infx",
            b"knko", b"lspf", b"lyvr", b"shmd", b"lmgm", b"vmgm", b"lnsr",
            b"fxrp", b"lspv", b"sn2P"}
# Recursos capazes de alterar visibilidade/composição ou exigir tratamento especial.
APPEARANCE = {b"vmsk", b"vsms", b"vscg", b"vogk", b"TySh", b"tySh", b"SoCo",
              b"SoLd", b"SoLE", b"PlLd", b"lfx2", b"lrFX", b"levl", b"curv",
              b"hue2", b"brit", b"grdm", b"selc", b"vibA", b"PtFl", b"GdFl",
              b"mixr", b"expA", b"blnc", b"nvrt", b"post", b"thrs", b"iOpa", b"brst", b"tsly"}


def _issue(layer, code, detail):
    layer["issues"].append({"code": code, "detail": detail})


def _read_layer(r: Reader, index: int, limits: Limits, hash_channels=False):
    top, left, bottom, right = (r.i32() for _ in range(4))
    width, height = right - left, bottom - top
    if width < 0 or height < 0:
        raise InvalidPSD("Retângulo de camada invertido.")
    if width > 30000 or height > 30000 or width * height > limits.layer_pixels:
        raise OutOfScope("Camada excede o orçamento de pixels do piloto.")
    n = r.u16()
    if n > 56:
        raise InvalidPSD("Número de canais fora do formato PSD.")
    channel_data = [(r.i16(), r.u32()) for _ in range(n)]
    if len({c for c, _ in channel_data}) != n:
        raise InvalidPSD("Canal duplicado na camada.")
    if r.read(4) != b"8BIM":
        raise InvalidPSD("Assinatura de modo de camada inválida.")
    blend = r.read(4)
    opacity, clipping, flags = r.u8(), r.u8(), r.u8()
    r.skip(1)
    extra = r.child(r.u32())
    mask_size = extra.u32()
    mask = None
    if hash_channels and (mask_size or any(c in (-2, -3) for c, _ in channel_data)):
        ids = {c for c, _ in channel_data}
        if mask_size != 20 or -2 not in ids or -3 in ids:
            raise OutOfScope("Esperada máscara raster simples com canal -2.")
        block = extra.child(mask_size)
        mt, ml, mb, mr = (block.i32() for _ in range(4))
        background, mask_flags = block.u8(), block.u8()
        if mask_flags or background not in (0, 255) or block.u16():
            raise OutOfScope("Opções de máscara fora do piloto.")
        if not (0 < mr-ml <= 30000 and 0 < mb-mt <= 30000):
            raise InvalidPSD("Dimensões de máscara inválidas.")
        mask = dict(left=ml, top=mt, right=mr, bottom=mb, width=mr-ml,
                    height=mb-mt, defaultColor=background)
    else:
        extra.skip(mask_size)
    blend_ranges_size = extra.u32()
    extra.skip(blend_ranges_size)
    nname = extra.u8()
    name = extra.read(nname).decode("mac_roman")
    extra.skip((-(1 + nname)) % 4)
    layer = dict(index=index, name=name, left=left, top=top, width=width, height=height,
                 opacity=opacity, visible=not bool(flags & 2),
                 blend=blend.decode("ascii", errors="replace"),
                 group_type=0, channels=[], tags=[], issues=[])
    if mask_size or any(c in (-2, -3) for c, _ in channel_data):
        _issue(layer, "MASCARA", "Máscara de camada/canal extra: psd-d pode cair ao extrair RGBA.")
    if clipping:
        _issue(layer, "CLIPPING", "Máscara de recorte requer tratamento explícito.")
    if blend_ranges_size:
        _issue(layer, "BLEND_RANGES", "Faixas de mistura não validadas.")
    if flags & 8 and flags & 16:
        _issue(layer, "PIXEL_IRRELEVANTE", "Camada não raster convencional.")
    while extra.remaining:
        if extra.remaining < 12:
            if extra.remaining <= 3 and not any(extra.read(extra.remaining)):
                break
            raise InvalidPSD("Cabeçalho de informação adicional truncado.")
        if len(layer['tags']) >= 256:
            raise OutOfScope('Metadados de camada excedem o orçamento do piloto.')
        signature, tag, length = extra.read(4), extra.read(4), extra.u32()
        if signature != b"8BIM":
            raise OutOfScope("Assinatura adicional fora do subconjunto PSD v1.")
        data = extra.child(length)
        tag_str = tag.decode("ascii", errors="replace")
        layer["tags"].append(tag_str)
        if tag == b"luni":
            chars = data.u32()
            if chars > 4096:
                raise OutOfScope("Nome Unicode excede o limite do piloto.")
            try:
                layer["name"] = data.read(chars * 2).decode("utf-16-be").removesuffix("\x00")
            except UnicodeDecodeError as exc:
                raise InvalidPSD("Nome Unicode inválido.") from exc
        elif tag in (b"lsct", b"lsdk"):
            group = data.u32()
            if group not in (0, 1, 2, 3):
                raise OutOfScope("Tipo de grupo desconhecido.")
            layer["group_type"] = group
            if length >= 12:
                if data.read(4) != b"8BIM":
                    raise InvalidPSD("Assinatura de mistura de grupo inválida.")
                blend = data.read(4)
                layer["blend"] = blend.decode("ascii", errors="replace")
        elif tag in APPEARANCE:
            _issue(layer, "RECURSO_APARENCIA", f"{tag_str}: recurso não tratado pelo leitor legado.")
        elif tag not in METADATA:
            _issue(layer, "TAG_DESCONHECIDA", f"Informação adicional não avaliada: {tag_str}.")
        data.finish()
        extra.skip(length % 2)
    if blend not in BLENDS or (blend == b"pass" and not layer["group_type"]):
        _issue(layer, "MISTURA", f"Modo {layer['blend']!r} pode ser convertido para Normal sem aviso.")
    if layer["group_type"] == 0:
        ids = {c for c, _ in channel_data}
        if ids not in ({0, 1, 2}, {-1, 0, 1, 2}):
            _issue(layer, "CANAIS", "Camada não é RGB/RGBA convencional.")
        if not width or not height:
            _issue(layer, "VAZIA", "Camada sem pixels raster.")
    if mask is not None:
        if layer["group_type"]:
            raise OutOfScope("Máscaras de grupo fora do piloto.")
        layer["mask"] = mask
    return layer, channel_data


def _packbits_row(data: bytes, width: int, digest=None):
    """Valida a linha e, opcionalmente, atualiza o hash dos pixels por trecho."""
    i = out = 0
    while i < len(data):
        code = data[i]
        i += 1
        if code <= 127:
            count = code + 1
            i += count
            out += count
        elif code >= 129:
            i += 1
            count = 257 - code
            out += count
        if i > len(data) or out > width:
            raise InvalidPSD("Linha RLE truncada ou expande além da largura.")
        if digest is not None:
            if code <= 127:
                digest.update(data[i-count:i])
            elif code >= 129:
                digest.update(data[i-1:i] * count)
    if out != width:
        raise InvalidPSD("Linha RLE não produz a largura declarada.")


def _zip_plane(r, width, height, prediction, digest):
    """Decode a single RGB8 plane without expanding beyond its pixel budget."""
    decoder = zlib.decompressobj()
    remaining = width * height
    column = previous = 0
    block = 65536
    pending = b""
    while not decoder.eof:
        if not pending and r.remaining:
            pending = r.read(min(block, r.remaining))
        try:
            data = decoder.decompress(pending, min(block, remaining + 1))
        except zlib.error as exc:
            raise InvalidPSD("Fluxo ZIP inválido no canal.") from exc
        if len(data) > remaining:
            raise InvalidPSD("Canal ZIP excede as dimensões declaradas.")
        if not pending and not data and not decoder.eof:
            raise InvalidPSD("Canal ZIP truncado.")
        pending = decoder.unconsumed_tail
        remaining -= len(data)
        if prediction:
            # PSD 8-bit horizontal deltas restart on each row, not each block.
            data = bytearray(data)
            for i, delta in enumerate(data):
                previous = (previous + delta) & 255
                data[i] = previous
                column += 1
                if column == width:
                    column = previous = 0
        digest.update(data)
    if remaining or decoder.unused_data or pending or r.remaining:
        raise InvalidPSD("Tamanho ou dados finais divergentes no canal ZIP.")


def _raster(r, compression, width, height, digest=None):
    if compression == 0:
        if digest is None:
            r.skip(width * height)
        else:
            for _ in range(height):
                digest.update(r.read(width))
        r.pad_end()
    elif compression == 1:
        # PSD v1 usa um tamanho uint16 por linha.
        r.need(2 * height)
        counts = [r.u16() for _ in range(height)]
        r.need(sum(counts))
        for size in counts:
            _packbits_row(r.read(size), width, digest)
        r.pad_end()


def _tree(layers):
    stack = []
    # O piloto original normaliza a ordem de frente para trás invertendo os registros.
    for layer in reversed(layers):
        kind = layer["group_type"]
        if kind == 3:
            if not stack:
                raise InvalidPSD("Fechamento de grupo sem abertura.")
            layer["parent_indices"] = [l["index"] for l in stack]
            stack.pop()
            continue
        layer["parent_indices"] = [l["index"] for l in stack]
        layer["effective_visible"] = layer["visible"] and all(l["visible"] for l in stack)
        if layer["visible"] and not layer["effective_visible"]:
            _issue(layer, "GRUPO_OCULTO", "A visibilidade herdada do grupo se perde no importador legado.")
        if kind in (1, 2):
            _issue(layer, "GRUPO", "Hierarquia/opacidade do grupo requer confirmação da montagem.")
            if len(stack) >= 128:
                raise OutOfScope("Hierarquia de grupos profunda demais para o piloto.")
            stack.append(layer)
    if stack:
        raise InvalidPSD("Grupo sem fechamento.")


def _inspect(file, size, limits, report, hash_channels):
    r = Reader(file, size)
    if r.read(4) != b"8BPS":
        raise InvalidPSD("Assinatura PSD incorreta.")
    version = r.u16()
    if version != 1:
        raise OutOfScope("Só PSD v1 é inspecionado; PSB e outras versões não são aprovados.")
    if any(r.read(6)):
        raise InvalidPSD("Campo reservado do cabeçalho não está zerado.")
    count, height, width, depth, mode = r.u16(), r.u32(), r.u32(), r.u16(), r.u16()
    report["header"] = dict(version=version, width=width, height=height, depth=depth,
                            color_mode=mode, composite_channels=count)
    if not (1 <= width <= 30000 and 1 <= height <= 30000 and 1 <= count <= 56):
        raise InvalidPSD("Dimensões ou canais fora do formato PSD v1.")
    if depth != 8 or mode != 3 or count not in (3, 4):
        raise OutOfScope("O leitor legado só é candidato para RGB8 com 3/4 canais.")
    if width * height > limits.canvas_pixels:
        raise OutOfScope("Tela excede o orçamento de pixels do piloto.")
    r.skip(r.u32())  # dados do modo de cor
    r.skip(r.u32())  # recursos de imagem: não interpretados neste piloto
    lm = r.child(r.u32())
    layers = []
    if lm.remaining:
        info = lm.child(lm.u32())
        if info.remaining:
            n = abs(info.i16())
            if n > limits.layers:
                raise OutOfScope("Quantidade de camadas excede o orçamento do piloto.")
            records = []
            total_pixels = total_tags = 0
            for index in range(n):
                layer, channels = _read_layer(info, index, limits, hash_channels)
                total_pixels += layer["width"] * layer["height"]
                if "mask" in layer:
                    total_pixels += layer["mask"]["width"] * layer["mask"]["height"]
                total_tags += len(layer["tags"])
                if total_tags > 32768:
                    raise OutOfScope("Metadados excedem o orçamento global do piloto.")
                if total_pixels > limits.layer_pixels:
                    raise OutOfScope("A soma dos pixels das camadas excede o orçamento do piloto.")
                records.append((layer, channels))
                layers.append(layer)
            for layer, channels in records:
                for channel_id, length in channels:
                    channel = info.child(length)
                    # Marcadores de grupo podem trazer canais vazios.
                    if length == 0 and layer["group_type"]:
                        continue
                    compression = channel.u16()
                    layer["channels"].append({"id": channel_id, "compression": compression})
                    if compression in (2, 3):
                        _issue(layer, "ZIP", "Compressão ZIP não suportada pelo psd-d atual.")
                    elif compression not in (0, 1):
                        raise InvalidPSD("Código de compressão inválido.")
                    if channel_id in (0, 1, 2, -1) or (hash_channels and channel_id == -2):
                        digest = sha256() if hash_channels else None
                        bounds = layer["mask"] if channel_id == -2 else layer
                        if compression in (2, 3):
                            if digest is not None:
                                _zip_plane(channel, bounds["width"], bounds["height"], compression == 3, digest)
                        else:
                            _raster(channel, compression, bounds["width"], bounds["height"], digest)
                        if digest is not None:
                            layer["channels"][-1].update(length=length, sha256=digest.hexdigest())
                    channel.finish()
            info.pad_end(3)  # alguns gravadores alinham os dados de camadas a 4 bytes
        if lm.remaining:
            global_mask = lm.u32()
            lm.skip(global_mask)
            if global_mask:
                report["issues"].append({"code":"MASCARA_GLOBAL", "detail":"Máscara global não avaliada."})
        if lm.remaining:
            if lm.remaining <= 3:
                lm.pad_end(3)
            else:
                report["issues"].append({"code":"INFO_GLOBAL", "detail":"Informação de camada global não avaliada."})
                lm.finish()
    report["layers"] = layers
    if not layers:
        raise OutOfScope("Documento sem camadas raster.")
    _tree(layers)
    # A composição não é usada na extração do legado. Validamos tamanho/linhas nos formatos
    # simples; ZIP de composição não é descompactado e nunca autoriza a rota legada.
    comp = r.u16()
    report["composite_compression"] = comp
    if comp == 0:
        r.skip(width * height * count)
        r.pad_end()
    elif comp == 1:
        _raster(r, 1, width, height * count)
    elif comp in (2, 3):
        report["issues"].append({"code":"ZIP_COMPOSITE","detail":"Composição ZIP não avaliada."})
    else:
        raise InvalidPSD("Código de compressão da composição inválido.")


def inspect(path: Path, limits: Limits = Limits(), *, hash_channels=False):
    report = {"schema_version": 1, "scope": "psd-d_0.6.3_preflight", "issues": [], "layers": []}
    try:
        with path.open("rb") as file:
            size = os.fstat(file.fileno()).st_size
            report["file_bytes"] = size
            if size > limits.file_bytes:
                raise OutOfScope("Arquivo excede o orçamento de bytes do piloto.")
            _inspect(file, size, limits, report, hash_channels)
        codes = {i["code"] for i in report["issues"]}
        codes.update(i["code"] for layer in report["layers"] for i in layer["issues"])
        if codes & {"ZIP", "MASCARA", "CANAIS", "VAZIA"}:
            report["status"] = "incompativel_legado"
        elif codes:
            report["status"] = "revisar"
        else:
            report["status"] = "candidato_legado"
    except OutOfScope as exc:
        report["status"] = "fora_escopo"
        report["issues"].append({"code":"LIMITE_OU_FORMATO","detail":str(exc)})
    except (InvalidPSD, OSError) as exc:
        report["status"] = "invalido"
        report["issues"].append({"code":"ESTRUTURA","detail":str(exc)})
    # Candidato não equivale a segurança garantida, nem autoriza processar arquivo hostil no editor.
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("psd", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    data = inspect(args.psd)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0 if data["status"] == "candidato_legado" else 2


if __name__ == "__main__":
    raise SystemExit(main())
