# analysis/parse_flowmon.py
# Usage:
#   python3 analysis/parse_flowmon.py --results_dir results --sim_time 30 --out_csv results/latency_metrics.csv
import argparse, os, re, csv, glob
import xml.etree.ElementTree as ET
# --- add this helper near the top of the file ---
import re

_DUR_RE = re.compile(r'^\s*([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*(ns|us|ms|s)?\s*$', re.IGNORECASE)
_UNIT_TO_SEC = {'ns': 1e-9, 'us': 1e-6, 'ms': 1e-3, 's': 1.0, None: 1.0}

def parse_duration_to_seconds(text):
    """
    Parse strings like '+133ns', '0.0149s', '1.2e+6ns' into seconds (float).
    Returns None if unparsable.
    """
    if text is None:
        return None
    m = _DUR_RE.match(text)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower() if m.group(2) else None
    return val * _UNIT_TO_SEC[unit]


def get_first_int(d, *keys, default=None):
    for k in keys:
        v = d.get(k)
        if v is not None:
            try:
                return int(v)
            except ValueError:
                pass
    return default

def get_first_float(d, *keys, default=None):
    for k in keys:
        v = d.get(k)
        if v is not None:
            try:
                return float(v)
            except ValueError:
                pass
    return default

def parse_classifier(root):
    """
    Build a map: flowId -> dict with {srcAddr, srcPort, dstAddr, dstPort}
    ns-3 FlowMonitor typically puts this under <Ipv4FlowClassifier>.
    """
    mapping = {}
    for clf in root.iter('Ipv4FlowClassifier'):
        for f in clf.iter('Flow'):
            fid = get_first_int(f.attrib, 'flowId')
            if fid is None:
                continue
            mapping[fid] = {
                'srcAddr': f.attrib.get('sourceAddress'),
                'srcPort': get_first_int(f.attrib, 'sourcePort'),
                'dstAddr': f.attrib.get('destinationAddress'),
                'dstPort': get_first_int(f.attrib, 'destinationPort'),
                'protocol': f.attrib.get('protocol')  # optional
            }
    return mapping

def parse_flow_stats(root):
    """
    Return list of dicts: each with flowId and basic stats.
    Be robust to:
      - stats as attributes on <Flow>
      - stats nested in a <FlowStats> child
    """
    flows = []
    for flow in root.iter('Flow'):
        # Prefer attributes on the Flow node
        attrs = flow.attrib.copy()
        fid = get_first_int(attrs, 'flowId')
        stats_node = None

        # Some dumps put stats in child <FlowStats>
        if not any(k in attrs for k in ('rxBytes','rxPackets','delaySum','lostPackets')):
            stats_node = flow.find('FlowStats')
            if stats_node is not None:
                attrs.update(stats_node.attrib)

        if fid is None:
            # Try child for flowId too
            if stats_node is not None:
                fid = get_first_int(stats_node.attrib, 'flowId')

        if fid is None:
            continue

        rxBytes = get_first_int(attrs, 'rxBytes', default=0)
        rxPkts  = get_first_int(attrs, 'rxPackets', default=0)
        lost    = get_first_int(attrs, 'lostPackets', default=0)

        # delaySum sometimes appears as a float seconds, or as an integer in ns units.
        delay_sum_attr = attrs.get('delaySum')
        avgDelay = 0.0
        if delay_sum_attr is not None and rxPkts > 0:
            delay_sum_s = parse_duration_to_seconds(delay_sum_attr)
            if delay_sum_s is not None:
                avgDelay = delay_sum_s / rxPkts

        flows.append({
            'flowId': fid,
            'rxBytes': rxBytes,
            'rxPkts': rxPkts,
            'lost': lost,
            'avgDelay': avgDelay
        })
    return flows

def parse_one(xml_path, sim_time, dl_port=5000):
    tree = ET.parse(xml_path)
    root = tree.getroot()

    classifier = parse_classifier(root)
    stats_list = parse_flow_stats(root)

    rows = []
    for st in stats_list:
        fid = st['flowId']
        ft = classifier.get(fid)
        if not ft:
            # If classifier missing, skip (we can't know ports)
            continue
        if ft['dstPort'] != dl_port:
            continue

        thr_mbps = st['rxBytes'] * 8.0 / (sim_time * 1e6) if sim_time > 0 else 0.0
        rows.append({
            'flow_id': fid,
            'src_addr': ft['srcAddr'],
            'src_port': ft['srcPort'],
            'dst_addr': ft['dstAddr'],
            'dst_port': ft['dstPort'],
            'rx_bytes': st['rxBytes'],
            'rx_packets': st['rxPkts'],
            'lost_packets': st['lost'],
            'avg_delay_s': st['avgDelay'],
            'throughput_mbps': thr_mbps,
        })
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--results_dir', default='results')
    ap.add_argument('--sim_time', type=float, default=30.0)
    ap.add_argument('--out_csv', default='results/latency_metrics.csv')
    ap.add_argument('--dl_port', type=int, default=5000)
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.results_dir, 'flowmon_latency_*ms.xml')))
    if not files:
        print(f"[parse_flowmon] No XML files found matching {args.results_dir}/flowmon_latency_*ms.xml")
        return 1

    all_rows = []
    for path in files:
        m = re.search(r'flowmon_latency_(\d+)ms\.xml', os.path.basename(path))
        lat_ms = int(m.group(1)) if m else None
        rows = parse_one(path, args.sim_time, dl_port=args.dl_port)
        for r in rows:
            r['latency_ms'] = lat_ms
            all_rows.append(r)

    # Keep only one row per latency (downlink), in case duplicates appear
    all_rows.sort(key=lambda r: (r['latency_ms'] if r['latency_ms'] is not None else 1e9, r['throughput_mbps']), reverse=True)

    # Group by latency_ms and pick the best (highest throughput) row
    by_lat = {}
    for r in all_rows:
        key = r['latency_ms']
        if key not in by_lat:
            by_lat[key] = r

    final_rows = [by_lat[k] for k in sorted(by_lat.keys())]

    if not final_rows:
        # Helpful diagnostics
        print("[parse_flowmon] Parsed 0 matching downlink flows.")
        print(f"- Looked at {len(files)} XML files:")
        for p in files[:10]:
            print(f"  {p}")
        print("- Possible causes:")
        print("  * FlowMonitor XML layout differs (this script tries both common formats).")
        print("  * Your downlink port isn’t 5000. If so, pass --dl_port <port>.")
        print("  * XMLs are empty or truncated.")
        return 1

    os.makedirs(os.path.dirname(args.out_csv), exist_ok=True)
    fieldnames = ['latency_ms','throughput_mbps','avg_delay_s','rx_bytes','rx_packets','lost_packets',
                  'src_addr','src_port','dst_addr','dst_port','flow_id']
    with open(args.out_csv, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in final_rows:
            w.writerow({
                'latency_ms': r['latency_ms'],
                'throughput_mbps': r['throughput_mbps'],
                'avg_delay_s': r['avg_delay_s'],
                'rx_bytes': r['rx_bytes'],
                'rx_packets': r['rx_packets'],
                'lost_packets': r['lost_packets'],
                'src_addr': r['src_addr'],
                'src_port': r['src_port'],
                'dst_addr': r['dst_addr'],
                'dst_port': r['dst_port'],
                'flow_id': r['flow_id'],
            })
    print(f"Wrote {args.out_csv} with {len(final_rows)} rows")
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
