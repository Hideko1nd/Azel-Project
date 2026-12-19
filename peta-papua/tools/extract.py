"""Tahap 1: baca ekstrak OSM (.osm.pbf) jadi struktur Python (pickle per ekstrak).
Jalankan: python3 tools/extract.py <file.osm.pbf> <hasil.pkl>   (butuh: pip install osmium)"""
import osmium, sys, pickle, math

BUILD_KEEP = ('building', 'building:levels', 'height', 'min_height', 'roof:levels', 'name', 'amenity', 'shop',
              'office', 'tourism', 'religion', 'healthcare', 'leisure', 'man_made', 'government', 'military', 'aeroway',
              'addr:street', 'addr:housenumber')
HW_KEEP = ('highway', 'name', 'ref', 'bridge', 'tunnel', 'oneway', 'surface', 'junction', 'lanes')
POI_KEYS = ('amenity', 'shop', 'tourism', 'healthcare', 'office', 'leisure', 'historic', 'man_made', 'aeroway',
            'emergency', 'craft', 'government', 'military', 'landuse', 'natural', 'power')
AREA_KINDS = {
    ('natural', 'water'), ('waterway', 'riverbank'), ('natural', 'wetland'), ('natural', 'beach'), ('natural', 'sand'),
    ('landuse', 'residential'), ('landuse', 'commercial'), ('landuse', 'industrial'), ('landuse', 'retail'),
    ('landuse', 'cemetery'), ('landuse', 'military'), ('landuse', 'port'), ('landuse', 'farmland'), ('landuse', 'reservoir'),
    ('landuse', 'basin'), ('landuse', 'quarry'), ('landuse', 'construction'), ('landuse', 'religious'),
    ('leisure', 'park'), ('leisure', 'pitch'), ('leisure', 'stadium'), ('leisure', 'sports_centre'), ('leisure', 'golf_course'),
    ('amenity', 'school'), ('amenity', 'university'), ('amenity', 'college'), ('amenity', 'hospital'),
    ('amenity', 'grave_yard'), ('amenity', 'marketplace'), ('amenity', 'parking'),
    ('aeroway', 'aerodrome'), ('aeroway', 'apron'), ('aeroway', 'runway'), ('aeroway', 'taxiway'),
    ('natural', 'bare_rock'), ('natural', 'glacier'), ('natural', 'scree'),
}


def tagd(tags, keys):
    return {k: tags[k] for k in keys if k in tags}


def ring(r):
    return [(n.lon, n.lat) for n in r]


class H(osmium.SimpleHandler):
    def __init__(s):
        super().__init__()
        s.buildings = []   # (id, outer, holes, tags)
        s.roads = []       # (id, coords, tags)
        s.waterways = []   # (id, coords, type, name)
        s.coast = []       # (id, coords)
        s.areas = []       # (id, kind, outers(list of rings), name, extra)
        s.lines = []       # (id, kind, coords, tags)   runway/taxiway lines, ferry, power
        s.pois = []        # (id, lon, lat, tags)
        s.places = []      # (id, lon, lat, tags)
        s.admin = []       # (id, level, name, outers, tags)

    def node(s, n):
        t = n.tags
        if len(t) == 0:
            return
        if 'place' in t and 'name' in t:
            s.places.append(('n%d' % n.id, n.location.lon, n.location.lat, dict(t)))
            return
        if t.get('natural') in ('peak', 'volcano', 'saddle', 'cave_entrance', 'waterfall', 'cape', 'bay') or \
                t.get('waterway') == 'waterfall':
            s.pois.append(('n%d' % n.id, n.location.lon, n.location.lat, dict(t)))
            return
        if any(k in t for k in POI_KEYS) or t.get('railway') == 'station' or t.get('public_transport') == 'station':
            if t.get('amenity') in ('bench', 'waste_basket', 'parking_space', 'vending_machine', 'waste_disposal', 'recycling'):
                return
            if t.get('power') and t.get('power') not in ('plant', 'substation', 'generator'):
                return
            if t.get('natural') and len(t) <= 2 and 'name' not in t:
                return
            s.pois.append(('n%d' % n.id, n.location.lon, n.location.lat, dict(t)))

    def way(s, w):
        t = w.tags
        if len(t) == 0:
            return
        try:
            if 'highway' in t:
                hw = t['highway']
                if hw in ('platform', 'bus_stop', 'proposed', 'abandoned', 'razed', 'corridor', 'elevator', 'rest_area', 'services'):
                    return
                if t.get('area') == 'yes':
                    return
                s.roads.append((w.id, [(n.lon, n.lat) for n in w.nodes], tagd(t, HW_KEEP)))
            if 'waterway' in t and t['waterway'] in ('river', 'stream', 'canal', 'drain', 'ditch', 'tidal_channel'):
                s.waterways.append((w.id, [(n.lon, n.lat) for n in w.nodes], t['waterway'], t.get('name', '')))
            if t.get('natural') == 'coastline':
                s.coast.append((w.id, [(n.lon, n.lat) for n in w.nodes]))
            if t.get('route') == 'ferry':
                s.lines.append((w.id, 'ferry', [(n.lon, n.lat) for n in w.nodes], {'name': t.get('name', ''), 'ref': t.get('ref', '')}))
            if t.get('aeroway') in ('runway', 'taxiway') and not w.is_closed():
                s.lines.append((w.id, t['aeroway'], [(n.lon, n.lat) for n in w.nodes], {'name': t.get('name', ''), 'ref': t.get('ref', '')}))
            if t.get('power') in ('line', 'minor_line'):
                s.lines.append((w.id, 'power', [(n.lon, n.lat) for n in w.nodes], {'voltage': t.get('voltage', '')}))
            if t.get('railway') in ('rail', 'narrow_gauge', 'light_rail', 'monorail'):
                s.lines.append((w.id, 'rail', [(n.lon, n.lat) for n in w.nodes], {'name': t.get('name', '')}))
            if t.get('barrier') in ('wall', 'retaining_wall', 'city_wall') or t.get('man_made') in ('pier', 'breakwater', 'groyne', 'bridge'):
                if not w.is_closed() or t.get('man_made') == 'pier':
                    s.lines.append((w.id, t.get('man_made') or t.get('barrier'), [(n.lon, n.lat) for n in w.nodes], {'name': t.get('name', '')}))
        except osmium.InvalidLocationError:
            pass

    def area(s, a):
        t = a.tags
        aid = ('w%d' % a.orig_id()) if a.from_way() else ('r%d' % a.orig_id())
        try:
            if t.get('boundary') == 'administrative' and not a.from_way():
                lvl = t.get('admin_level', '')
                if lvl in ('2', '4', '5', '6'):
                    outers = [ring(o) for o in a.outer_rings()]
                    s.admin.append((aid, lvl, t.get('name', ''), outers, tagd(t, ('name', 'name:en', 'name:id', 'ref', 'population', 'ISO3166-2', 'wikidata', 'type'))))
                return
            if 'building' in t and t['building'] != 'no':
                for o in a.outer_rings():
                    outer = ring(o)
                    holes = [ring(i) for i in a.inner_rings(o)]
                    s.buildings.append((aid, outer, holes, tagd(t, BUILD_KEEP)))
                # buildings carrying POI tags
                if any(k in t for k in ('amenity', 'shop', 'tourism', 'healthcare', 'office', 'leisure', 'historic', 'aeroway', 'government')):
                    o = next(iter(a.outer_rings()))
                    r = ring(o)
                    cx = sum(p[0] for p in r) / len(r); cy = sum(p[1] for p in r) / len(r)
                    s.pois.append((aid, cx, cy, dict(t)))
                return
            kind = None
            for k, v in AREA_KINDS:
                if t.get(k) == v:
                    kind = k + '=' + v
                    break
            if kind is None and t.get('natural') == 'water':
                kind = 'natural=water'
            if kind:
                outers = []
                for o in a.outer_rings():
                    outers.append((ring(o), [ring(i) for i in a.inner_rings(o)]))
                s.areas.append((aid, kind, outers, t.get('name', ''), tagd(t, ('water', 'iata', 'icao', 'ele', 'name:en', 'aerodrome:type', 'aerodrome', 'ref', 'surface', 'sport'))))
            # area POIs (non-building)
            if any(k in t for k in ('amenity', 'tourism', 'aeroway', 'leisure', 'historic', 'office', 'shop', 'healthcare', 'military')) and 'name' in t:
                o = next(iter(a.outer_rings()))
                r = ring(o)
                cx = sum(p[0] for p in r) / len(r); cy = sum(p[1] for p in r) / len(r)
                s.pois.append((aid, cx, cy, dict(t)))
        except (osmium.InvalidLocationError, StopIteration, ZeroDivisionError):
            pass


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    h = H()
    h.apply_file(src, locations=True, idx='flex_mem')
    out = {k: getattr(h, k) for k in ('buildings', 'roads', 'waterways', 'coast', 'areas', 'lines', 'pois', 'places', 'admin')}
    print(src, {k: len(v) for k, v in out.items()})
    with open(dst, 'wb') as f:
        pickle.dump(out, f, protocol=5)
