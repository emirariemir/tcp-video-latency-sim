# analysis/plot_latency.py
# Usage:
#   python3 analysis/plot_latency.py --csv results/latency_metrics.csv --outdir results
import argparse, csv, os
import matplotlib.pyplot as plt

def read_rows(csv_path):
    rows = []
    with open(csv_path, newline='') as f:
        r = csv.DictReader(f)
        for row in r:
            rows.append({
                'latency_ms': int(row['latency_ms']),
                'throughput_mbps': float(row['throughput_mbps']),
                'avg_delay_s': float(row['avg_delay_s']),
            })
    rows.sort(key=lambda r: r['latency_ms'])
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--csv', default='results/latency_metrics.csv')
    ap.add_argument('--outdir', default='results')
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    rows = read_rows(args.csv)
    x = [r['latency_ms'] for r in rows]
    y_thr = [r['throughput_mbps'] for r in rows]
    y_delay_ms = [r['avg_delay_s'] * 1000.0 for r in rows]

    # Plot 1: Throughput vs Latency
    plt.figure()
    plt.plot(x, y_thr, marker='o')
    plt.title('Throughput vs Added One-way Latency')
    plt.xlabel('Added One-way Latency (ms)')
    plt.ylabel('Throughput (Mbps)')
    plt.grid(True)
    out1 = os.path.join(args.outdir, 'throughput_vs_latency.png')
    plt.savefig(out1, bbox_inches='tight')
    print(f"Saved {out1}")

    # Plot 2: Avg Packet Delay vs Latency
    plt.figure()
    plt.plot(x, y_delay_ms, marker='o')
    plt.title('Average Packet Delay vs Added One-way Latency')
    plt.xlabel('Added One-way Latency (ms)')
    plt.ylabel('Average Packet Delay (ms)')
    plt.grid(True)
    out2 = os.path.join(args.outdir, 'avgdelay_vs_latency.png')
    plt.savefig(out2, bbox_inches='tight')
    print(f"Saved {out2}")

if __name__ == '__main__':
    main()
