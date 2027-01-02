import sys

import fontforge
import psMat

infile, outfile = sys.argv[1], sys.argv[2]
# Remaining args: CODEPOINT:NAME:SVG  e.g. 0xE900:nvidia:.../nvidia.svg
specs = sys.argv[3:]

REF_CODEPOINT = 0xF0874

font = fontforge.open(infile)

if REF_CODEPOINT in font:
    ref = font[REF_CODEPOINT]
    rx0, ry0, rx1, ry1 = ref.boundingBox()
else:
    rx0, ry0, rx1, ry1 = 0.0, 0.0, float(font.em), float(font.em)

box_h = ry1 - ry0
box_w = float(font.em) * 0.95
ref_cy = (ry0 + ry1) / 2.0
bearing = int(font.em * 0.08)

for spec in specs:
    codepoint, name, svgfile = spec.split(":", 2)
    # Claude starburst is square-ish; fitting it to the ref icon's 500-unit
    # height renders as a blob at 11.5pt. Use capHeight instead so the
    # radiating strokes stay distinct.
    if name == "claude":
        box_h = float(font.capHeight)
        target_cy = float(font.capHeight) / 2.0
    else:
        target_cy = ref_cy
    glyph = font.createChar(int(codepoint, 16), name)
    glyph.clear()
    glyph.importOutlines(svgfile, ("correctdir",))
    glyph.transform(psMat.scale(1, -1))
    glyph.removeOverlap()

    bx0, by0, bx1, by1 = glyph.boundingBox()
    glyph_w, glyph_h = bx1 - bx0, by1 - by0

    if glyph_w > 0 and glyph_h > 0:
        glyph.transform(psMat.scale(min(box_w / glyph_w, box_h / glyph_h)))
        bx0, by0, bx1, by1 = glyph.boundingBox()

    cur_cy = (by0 + by1) / 2.0
    glyph.transform(psMat.translate(0.0, target_cy - cur_cy))

    bx0, _, bx1, _ = glyph.boundingBox()
    glyph.transform(psMat.translate(bearing - bx0, 0.0))
    _, _, bx1, _ = glyph.boundingBox()
    glyph.width = int(bx1 + bearing)

    glyph.addExtrema()
    glyph.round()

    # Claude's SVG fill (#D97757) is dropped by importOutlines, so the
    # glyph renders black. Give it a single-palette COLR/CPAL layer
    # (palette 0, color #D97757) so renderers that support COLR paint
    # the starburst orange instead of black. COLR/CPAL v0, per the
    # OpenType spec: the COLR base/layer records hold *glyph IDs*, not
    # codepoints. FontForge assigns IDs in encoding order (.notdef=0,
    # .null=1, then glyphs by ascending unicode), so compute the ID
    # from the font's current glyph set.
    if name == "claude":
        import struct
        # CPAL v0: header (version, numPaletteEntries, numPalettes,
        # numColorRecords, goffsetFirstColorRecord) then one H offset
        # (startIndex) then one BGRA color record.
        cpal = struct.pack(">HHHHL", 0, 1, 1, 1, 14) + struct.pack(">H", 0) + bytes([0x57, 0x77, 0xD9, 0xFF])
        # COLR v0: header (version, BaseGlyphRecordCount,
        # BaseGlyphRecordArray offset, LayerRecordArray offset,
        # LayerRecordCount) then one BaseGlyphRecord
        # (BaseGlyph, FirstLayerIndex, NumLayers) then one
        # LayerRecord (LayerGlyph, PaletteIndex).
        gid = 2 + sum(1 for x in font.glyphs()
                       if getattr(x, "unicode", -1) not in (-1, None)
                       and x.unicode < int(codepoint, 16))
        colr = struct.pack(">HHIIH", 0, 1, 14, 20, 1) + struct.pack(">HHH", gid, 0, 1) + struct.pack(">HH", gid, 0)
        font.setTableData("CPAL", cpal)
        font.setTableData("COLR", colr)
        glyph.color = 0

font.generate(outfile)
font.close()
