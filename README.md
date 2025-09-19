# TCP Video Latency Simulation (ns-3)

This repository contains a simple ns-3 learning project that investigates how **TCP-based video streaming behaves under increased latency in mobile network scenarios**.

The work is inspired by the white paper:  
**“TCP Video Streaming and Mobile Networks: Not A Love Story, But Better With Context”**  
by Florian Metzger, Eirini Liotou, Christian Moldovan, and Tobias Hossfeld.

That paper introduced a simulation framework to study the complex interplay between TCP video streaming and mobile network properties such as delay, congestion, and handovers. This repo is my attempt to reproduce a *simplified version* of their experiments — focusing only on the **latency scenario** — to see the results myself and to build a foundation for potential future research on mobile-app streaming strategies.


## Motivation

As the paper shows, even small increases in latency can drastically harm video streaming QoE (stalling, reduced throughput). I wanted to replicate this effect in a controlled setup and learn:  

1. How TCP flows react to increasing one-way delay.  
2. How throughput, packet loss, and delays scale as latency grows.  
3. How ns-3 (and its LTE module) can be used to simulate mobile-network streaming.  

This repo is also my first hands-on project with **ns-3**, so it doubles as a way to understand simulation frameworks and network modeling.

## Repository Structure

```
tcp-video-latency-sim/
│
├── README.md
├── latency_tcp_video.cc # Main ns-3 simulation script
├── scripts/
│ └── run_sweep.sh # Automates runs across different latency values
├── results/
│ ├── flowmon_latency_0ms.xml # Raw FlowMonitor output (generated)
│ ├── flowmon_latency_50ms.xml
│ ├── flowmon_latency_100ms.xml
│ ├── flowmon_latency_200ms.xml
│ ├── flowmon_latency_300ms.xml
│ ├── flowmon_latency_500ms.xml
│ ├── latency_metrics.csv # Aggregated results (generated)
│ ├── throughput_vs_latency.png
│ └── delay_vs_latency.png
└── analysis/
  ├── parse_flowmon.py # Parse ns-3 FlowMonitor XML into CSV
  └── plot_results.py # Generate plots from CSV
```

- **`latency_tcp_video.cc`**  
  The main C++ ns-3 simulation script. It sets up:
  - A single User Equipment (UE), base station (eNB), and Packet Gateway (PGW).
  - A TCP flow from a “video server” to the UE.
  - Configurable one-way latency (`extraLatencyMs`) on the Internet link.
  - FlowMonitor to track throughput, delay, and packet loss.  

- **`scripts/run_sweep.sh`**  
  A Bash helper script that runs the simulation multiple times with different latency values (e.g., 0, 50, 100, 200, 300, 500 ms). Results are stored in `results/`.

- **`analysis/parse_flowmon.py`**  
  A Python parser that reads FlowMonitor XML and extracts key metrics:
  - Total received bytes  
  - Average throughput (Mbps)  
  - Average end-to-end delay  
  - Packet loss statistics  

- **`analysis/plot_results.py`**  
  Generates line plots (`throughput_vs_latency.png`, `delay_vs_latency.png`) to visualize the effect of latency on throughput and delay.

## Example Results

- As expected, **throughput collapses sharply** as latency increases:  
  ~2 Mbps at 0 ms → ~0.54 Mbps at 50 ms → ~0.08 Mbps at 500 ms.  

- **Average delay** rises in proportion to the artificial latency we inject:  
  from a baseline of ~15 ms at 0 ms extra latency up to ~515 ms at +500 ms.  

- **Packet loss** remains relatively low, but combined with slower ACK feedback it further reduces the effective throughput.  

These results match the findings of Metzger et al. and demonstrate how TCP’s stop-and-wait nature, when combined with high round-trip times, makes it ill-suited for video streaming over mobile networks.

## How to Run

1. Copy `latency_tcp_video.cc` into your **ns-3 `scratch/` directory** so that ns-3 can build and run it:
```bash
cp latency_tcp_video.cc ~/ns-3.45/scratch/
```
2. Run a single simulation (default parameters):
```bash
cd ~/ns-3.45
./ns3 run "scratch/latency_tcp_video.cc"
````
3. Run the latency sweep (multiple runs at 0, 50, 100, 200, 300, 500 ms):
```bash
chmod +x scripts/run_sweep.sh
./scripts/run_sweep.sh
```
4.Parse results into a CSV:
```bash
python3 analysis/parse_flowmon.py \
  --results_dir results \
  --sim_time 30 \
  --out_csv results/latency_metrics.csv
```
5. Generate plots from the CSV:
```bash
python3 analysis/plot_results.py \
  --csv results/latency_metrics.csv \
  --outdir results
```

## Future Work

Right now this project only covers the **latency scenario**, but I don’t want to stop here. I’m still learning the nuts and bolts of how TCP and mobile networks work, and I’d love to grow this into something bigger.

- Next up, I want to try out the **bottleneck** and **mobility** scenarios from the paper, so I can see what happens when the link gets congested or when the phone switches between base stations.  
- I also want to play with the **application side** — for example, building a little “SegmentPuller” client in ns-3 to see how real video players stall when network conditions aren’t great.  
- On the practical side, my goal is to use what I learn here to **make better apps**. Not just building features, but understanding the background of mobile networks and coming up with smarter algorithms so apps can actually handle bad connections gracefully.  

This is just a first step, but I’m excited to keep pushing. I don’t just want to *make apps* — I want to understand the mobile tech underneath, and hopefully design solutions that make streaming and mobile experiences smoother in the real world.