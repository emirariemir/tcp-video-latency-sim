#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/internet-module.h"
#include "ns3/point-to-point-module.h"
#include "ns3/applications-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/lte-module.h"
#include "ns3/mobility-module.h"
#include "ns3/epc-helper.h"
#include <fstream>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE("LatencyTcpVideo");

int main (int argc, char *argv[])
{
  double    simTime        = 30.0;     // seconds
  uint32_t  extraLatencyMs = 0;        // extra one-way latency on Internet link
  std::string tcpType      = "ns3::TcpNewReno";
  bool      enablePcap     = false;
  std::string flowmonOut   = "results/flowmon_latency.xml"; // XML output path

  CommandLine cmd;
  cmd.AddValue("simTime", "Simulation time (s)", simTime);
  cmd.AddValue("extraLatencyMs", "Extra one-way latency (ms) on Internet link", extraLatencyMs);
  cmd.AddValue("tcpType", "TCP typeid (e.g., ns3::TcpNewReno)", tcpType);
  cmd.AddValue("enablePcap", "Enable pcap on the Internet link", enablePcap);
  cmd.AddValue("flowmonOut", "FlowMonitor XML output path", flowmonOut);
  cmd.Parse (argc, argv);

  Config::SetDefault ("ns3::TcpL4Protocol::SocketType", StringValue (tcpType));

  // LTE + EPC
  Ptr<PointToPointEpcHelper> epcHelper = CreateObject<PointToPointEpcHelper> ();
  Ptr<LteHelper>             lteHelper = CreateObject<LteHelper> ();
  lteHelper->SetEpcHelper (epcHelper);
  lteHelper->SetAttribute ("UseIdealRrc", BooleanValue (false));
  Ptr<Node> pgw = epcHelper->GetPgwNode ();

  // Remote host
  NodeContainer remoteHostContainer;
  remoteHostContainer.Create (1);
  Ptr<Node> remoteHost = remoteHostContainer.Get(0);
  InternetStackHelper internet;
  internet.Install (remoteHostContainer);

  // Internet link (inject baseline 10ms + extraLatencyMs)
  PointToPointHelper p2p;
  p2p.SetDeviceAttribute  ("DataRate", StringValue ("1Gbps"));
  p2p.SetChannelAttribute ("Delay", StringValue (std::to_string (10 + extraLatencyMs) + "ms"));
  NetDeviceContainer internetDevices = p2p.Install (pgw, remoteHost);

  Ipv4AddressHelper ipv4h;
  ipv4h.SetBase ("1.0.0.0", "255.0.0.0");
  Ipv4InterfaceContainer internetIfaces = ipv4h.Assign (internetDevices);

  // Route on RemoteHost to UE subnet via PGW
  Ipv4StaticRoutingHelper ipv4RoutingHelper;
  Ptr<Ipv4StaticRouting> rhRouting =
      ipv4RoutingHelper.GetStaticRouting (remoteHost->GetObject<Ipv4> ());
  rhRouting->AddNetworkRouteTo (Ipv4Address ("7.0.0.0"), Ipv4Mask ("255.0.0.0"), 1);

  // eNB + UE (fixed positions)
  NodeContainer enbNodes, ueNodes;
  enbNodes.Create (1);
  ueNodes.Create  (1);

  MobilityHelper mobility;
  Ptr<ListPositionAllocator> pos = CreateObject<ListPositionAllocator> ();
  pos->Add (Vector (0.0, 0.0, 0.0)); // eNB
  mobility.SetPositionAllocator (pos);
  mobility.SetMobilityModel ("ns3::ConstantPositionMobilityModel");
  mobility.Install (enbNodes);

  MobilityHelper mobilityUe;
  mobilityUe.SetMobilityModel ("ns3::ConstantPositionMobilityModel");
  mobilityUe.Install (ueNodes);

  internet.Install (ueNodes);

  // LTE devices + attach
  NetDeviceContainer enbDevs = lteHelper->InstallEnbDevice (enbNodes);
  NetDeviceContainer ueDevs  = lteHelper->InstallUeDevice  (ueNodes);
  Ipv4InterfaceContainer ueIfaces = epcHelper->AssignUeIpv4Address (ueDevs);
  lteHelper->Attach (ueDevs.Get (0), enbDevs.Get (0));

  // UE default route so ACKs work
  for (uint32_t i = 0; i < ueNodes.GetN(); ++i) {
    Ptr<Ipv4StaticRouting> ueStaticRouting =
        ipv4RoutingHelper.GetStaticRouting (ueNodes.Get(i)->GetObject<Ipv4>());
    ueStaticRouting->SetDefaultRoute (epcHelper->GetUeDefaultGatewayAddress(), 1);
  }

  // TCP "video-like" flow: RemoteHost -> UE:5000
  uint16_t dlPort = 5000;
  PacketSinkHelper sinkHelper ("ns3::TcpSocketFactory",
                               InetSocketAddress (Ipv4Address::GetAny (), dlPort));
  auto sinkApps = sinkHelper.Install (ueNodes.Get (0));
  sinkApps.Start (Seconds (0.2));
  sinkApps.Stop  (Seconds (simTime));

  BulkSendHelper bulk ("ns3::TcpSocketFactory",
                       InetSocketAddress (ueIfaces.GetAddress (0), dlPort));
  bulk.SetAttribute ("MaxBytes", UintegerValue (0));
  auto bulkApps = bulk.Install (remoteHost);
  bulkApps.Start (Seconds (0.3));
  bulkApps.Stop  (Seconds (simTime - 0.1));

  if (enablePcap) {
    p2p.EnablePcapAll ("results/latency_internet");
  }

  // FlowMonitor
  FlowMonitorHelper fmHelper;
  Ptr<FlowMonitor> monitor = fmHelper.InstallAll ();

  Simulator::Stop (Seconds (simTime));
  Simulator::Run ();

  // Serialize stats to XML for analysis scripts
  // Ensure 'results/' exists, run_sweep.sh handles everythin.
  monitor->CheckForLostPackets ();
  monitor->SerializeToXmlFile (flowmonOut, true, true);

  // nice for eyeballing a single run
  auto stats = monitor->GetFlowStats ();
  Ptr<Ipv4FlowClassifier> classifier =
      DynamicCast<Ipv4FlowClassifier> (fmHelper.GetClassifier ());
  std::cout << "==== Flow stats ====\n";
  for (auto const &it : stats) {
    auto t = classifier->FindFlow (it.first);
    if (t.destinationPort == dlPort || t.sourcePort == dlPort) {
      double throughputMbps = it.second.rxBytes * 8.0 / (simTime * 1e6);
      double avgDelay = (it.second.rxPackets > 0)
                        ? it.second.delaySum.GetSeconds() / it.second.rxPackets
                        : 0.0;
      std::cout << t.sourceAddress << ":" << t.sourcePort << " -> "
                << t.destinationAddress << ":" << t.destinationPort << "\n";
      std::cout << "  RxBytes=" << it.second.rxBytes
                << "  Throughput(Mbps)=" << throughputMbps
                << "  AvgDelay(s)=" << avgDelay
                << "  Lost=" << it.second.lostPackets << "\n";
    }
  }

  Ptr<PacketSink> sink = DynamicCast<PacketSink> (sinkApps.Get(0));
  std::cout << "UE sink total RX bytes: " << sink->GetTotalRx() << std::endl;

  Simulator::Destroy ();
  return 0;
}
