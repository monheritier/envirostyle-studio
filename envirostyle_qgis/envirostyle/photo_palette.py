"""QGIS-free and offline photo -> palette color analysis.

The pure-Python engine accepts pixel triples. GUI adapters decode PNG/JPG with
QImage; headless callers can use Pillow if they have it installed. An image is
an *aesthetic input*, never a classification or scientific data source.
"""
from __future__ import annotations
from collections import Counter
from math import sqrt
from .matching import to_oklch


def _hex(c):
    return '#'+''.join(f'{max(0,min(255,int(round(v)))):02X}' for v in c)


def _rgb(h):
    return tuple(int(h[i:i+2],16) for i in (1,3,5))


def _blend(a,b,frac):
    ra,rb=_rgb(a),_rgb(b)
    return _hex([ra[i]*(1-frac)+rb[i]*frac for i in range(3)])


def _perceptual(hex_):
    L,c,h=to_oklch(hex_)
    from math import cos,sin,radians
    return (L*1.9,c*cos(radians(h))*3,c*sin(radians(h))*3)


def _dist(a,b):
    return sqrt(sum((x-y)**2 for x,y in zip(a,b)))


def extract_photo_palette_pixels(pixels, n=5):
    """Deterministic weighted swatches from iterable of RGB pixel tuples.

    White/near-gray backgrounds are downweighted, not stripped completely.
    Uses no ML services or runtime external dependencies.
    """
    if not 3 <= n <= 8:
        raise ValueError('Richieste fra 3 e 8 tonalità.')
    colors=Counter()
    for pixel in pixels:
        if not isinstance(pixel, (list,tuple)) or len(pixel)<3:
            continue
        try:
            r,g,b=[max(0,min(255,int(v))) for v in pixel[:3]]
        except (ValueError,TypeError):
            continue
        colors[(r//12*12+6,g//12*12+6,b//12*12+6)]+=1
    if len(colors)<n:
        raise ValueError('Immagine con colori insufficienti per una palette.')
    ranked=[]
    total=sum(colors.values())
    for c,count in colors.items():
        hx=_hex(c)
        L,chrom,_=to_oklch(hx)
        # Don't allow a white photo backdrop to crowd out colored features.
        weight=(count/total)**.65 * (0.25 if chrom < .02 and L>.92 else 1.0)
        ranked.append((hx,weight,_perceptual(hx)))
    ranked.sort(key=lambda t:(-t[1],t[0]))
    # Greedy max-min seed selection prioritizes useful distinct tones.
    picked=[ranked[0]]
    while len(picked)<n:
        options=[(weight * min(_dist(lab,p[2]) for p in picked)**.95,hx,weight,lab)
                 for hx,weight,lab in ranked if hx not in {x[0] for x in picked}]
        if not options:
            break
        _,hx,w,lab=max(options)
        picked.append((hx,w,lab))
    # Order light to dark, leaving user choice of role assignment to Map Makeover.
    picked.sort(key=lambda item:-to_oklch(item[0])[0])
    return [p[0] for p in picked]


def photo_presets_from_swatches(swatches):
    """Four non-destructive map theme proposals based on extracted photo tones.

    Candidate semantic colors are selected conservatively. If a red-only photo
    has no plausible aquatic tint, fallback water blue is used and disclosed.
    """
    from .matching import clean_hex
    swatches=[clean_hex(x) for x in swatches]
    if len(swatches)<3:
        raise ValueError('Servono almeno 3 colori.')
    lch={h:to_oklch(h) for h in swatches}
    def by_range(lo,hi):
        return [h for h in swatches if lo<=lch[h][2]<=hi and lch[h][1]>=.035]
    blues=by_range(170,255)
    greens=by_range(75,169)
    neutral=sorted(swatches,key=lambda h:(lch[h][1],-lch[h][0]))
    warm=sorted(swatches,key=lambda h:lch[h][1],reverse=True)
    lightest=max(swatches,key=lambda h:lch[h][0])
    defaults=[]
    if not blues: defaults.append('Acqua: blu sostitutivo perché nella foto manca una tinta plausibile.')
    if not greens: defaults.append('Verde: verde naturale sostitutivo per leggibilità semantica.')
    water=blues[0] if blues else '#86BAC5'
    green=greens[0] if greens else '#B6C5A3'
    built=_blend(neutral[0],'#F5F2ED',.30)
    accent=warm[0]
    background=_blend(lightest,'#FFFFFF',.87)
    base={'water':water,'green':green,'built':built,'accent':accent,
          'background':background,'roads':_blend(built,background,.55)}
    # Treat photographic map *styles* consistently with the seasonal and
    # annual inspiration palettes. The original photograph swatches remain
    # intact as provenance in the Natural proposal; edited proposals display
    # the colours that QGIS will actually use, not the untouched photo pixels.
    from .palette_treatments import treat_map_roles
    soft, soft_outlines = treat_map_roles(base, 'soft')
    contrast, contrast_outlines = treat_map_roles(base, 'accessible')
    mods = [
        ('Da Foto · Naturale', 'Colori della foto con ruoli cartografici conservativi', base, {}),
        ('Da Foto · Soft', 'Toni pastello e strade delicate; colori della foto armonizzati',
         soft, soft_outlines),
        ('Da Foto · Contrasto', 'Riempimenti distinti e contorni di supporto per la leggibilità',
         contrast, contrast_outlines),
    ]
    result = []
    for i, (name, subtitle, roles, outlines) in enumerate(mods, 1):
        chips = swatches[:5] if i == 1 else [roles[r] for r in
                                              ('water', 'green', 'built', 'accent', 'roads')]
        result.append({'id': f'photo_{i}', 'name': name, 'subtitle': subtitle,
                       'theme': 'muted_earth', 'water_scheme': 'adriatic',
                       'colors': dict(roles), 'outlines': dict(outlines),
                       'swatches': chips,
                       'warnings': defaults + ['Palette fotografica estetica, non scala scientifica.'],
                       'design_only': True, 'photo_derived': True})
    # the golden-angle harmony of the most vivid tone of the photo, second so it is seen first
    from .harmony_builder import most_vivid, proposal
    tuned=proposal(most_vivid(swatches),pid='photo_harmony',name='Da Foto · Armonia',
                   subtitle='Colore più vivo della foto come Principale, accento ad angolo aureo')
    tuned.update(design_only=True,photo_derived=True,
                 warnings=['Palette fotografica estetica, non scala scientifica.'])
    result.insert(1,tuned)
    return result


def photo_palettes_from_image(path, n=5):
    """Headless helper: optional Pillow, not a required core dependency."""
    try:
        from PIL import Image,ImageOps
    except ImportError as exc:
        raise RuntimeError('Per leggere immagini fuori da QGIS installa Pillow; il motore usa solo stdlib.') from exc
    with Image.open(path) as original:
        im=ImageOps.exif_transpose(original).convert('RGB')
        im.thumbnail((128,128))
        return extract_photo_palette_pixels(list(im.getdata()),n)


def make_photo_palette_pack(swatches):
    """Export format compatible with import_palette_pack(), no image path stored."""
    from hashlib import sha256
    seed=''.join(swatches).upper()
    name='photo_'+sha256(seed.encode('ascii')).hexdigest()[:12]
    natural=photo_presets_from_swatches(swatches)[0]
    entry={'id':name,'name':'My Photo · '+name[-6:].upper(), 'short':'My Photo',
        'group':'my_photos','source_images':[],
        'swatches':[{'hex':h,'order':i+1} for i,h in enumerate(natural['swatches'])],
        'map_roles':natural['colors'],'water_scheme':'adriatic',
        'use':'Palette estetica estratta da una foto privata e adattata ai ruoli cartografici.',
        'avoid':'Non valida per mappe di rischio, misure o dati categoriali senza una legenda specifica.',
        'keywords':['photo','personal','inspiration','offline'],
        'provenance':'local_user_photo_colors_only',
        'accuracy':'Colori campionati dalla foto: possono differire dai valori originali per compressione e illuminazione.',
        'classification':'basemap_design_only',
        'sectors':['cartographic_art','urban_planning','inspiration'],
        'applicable_layers':['water','buildings','green_spaces','roads'],
        'map_intents':['photo_inspired_basemap'], 'suitability':'simple_style_only',
        'data_guardrail':'Never recolor thematic or scientific renderers automatically.'}
    return {'kind':'envirostyle_palette_pack','schema_version':'0.6.1',
        'collections':{'my_photos':{'name':'Le mie foto', 'ids':[name],
                 'description':'Palette personali elaborate offline dalle immagini.'}},
        'palettes':[entry]}
