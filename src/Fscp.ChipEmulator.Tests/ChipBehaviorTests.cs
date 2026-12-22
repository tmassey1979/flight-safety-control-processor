using Fscp.ChipEmulator;
using Xunit;

// Directed behavior checks of the emulator through its register interface, mirroring
// hw/tb/tb_fscp_core.sv. Exact RTL equivalence is checked separately by hw/run_sims.sh
// (identical random traces on RTL and emulator, every cycle compared).
public class ChipBehaviorTests
{
    private static FscpChipBus NewChip(int fifoDepth = 4)
    {
        var bus = new FscpChipBus(new FscpChip(numSources: 4, fifoDepth: fifoDepth));
        bus.PowerOnReset();
        return bus;
    }

    private static void Configure(FscpChipBus bus)
    {
        bus.Write(Registers.MaxStateAgeNs, 1_000_000);
        bus.Write(Registers.MaxDecisionAgeNs, 1_000_000);
        bus.Write(Registers.MaxSkewNs, 100_000);
        bus.Write(Registers.HbMinCycles, 0);
        bus.Write(Registers.HbMaxCycles, 2_000);
        for (int k = 0; k < 4; k++) bus.Write((byte)(Registers.SrcMaxAgeBase + 4 * k), 1_000_000);
        bus.Heartbeat();
    }

    private static void FreshSamples(FscpChipBus bus, uint seq)
    {
        ulong now = bus.ReadNowNs();
        for (byte s = 0; s < 4; s++) { bus.StreamSample(new SensorSample(s, seq, now, 1, true, true)); bus.Idle(1); }
        bus.Idle(4);
    }

    [Fact]
    public void ReadsChipId() => Assert.Equal(FscpChip.ChipId, NewChip().Read(Registers.Id));

    [Fact]
    public void StartsFailClosed()
    {
        var bus = NewChip();
        var st = bus.ReadStatus();
        Assert.False(st.SnapshotTaken);
        Assert.False(st.SupervisorHealthy);
        Assert.Equal(FabricValidity.Invalid, st.Ingress);
        bus.SubmitIntent(1, permitted: true, constrained: false, ReasonCodes.PolicyBase);
        st = bus.ReadStatus();
        Assert.Equal(DecisionKind.Reject, st.DecisionKind);
        Assert.Equal(ReasonCodes.SupervisorUnhealthy, st.DecisionReason);
        Assert.Equal(0u, st.BoundaryRecorded);
    }

    [Fact]
    public void GovernedAcceptAndConstrainAreRecorded_RejectIsNot()
    {
        var bus = NewChip();
        Configure(bus);
        FreshSamples(bus, 1);
        bus.TakeSnapshot();
        Assert.Equal(FabricValidity.Valid, bus.ReadStatus().Ingress);
        bus.SubmitIntent(10, true, false, ReasonCodes.PolicyBase + 1);
        bus.SubmitIntent(11, true, true, ReasonCodes.PolicyBase + 2);
        bus.SubmitIntent(12, false, false, ReasonCodes.PolicyBase + 3);
        var st = bus.ReadStatus();
        Assert.Equal(DecisionKind.Reject, st.DecisionKind);
        Assert.Equal(BoundaryStatus.NotPermitted, st.LastBoundaryResult);
        Assert.Equal(2u, st.BoundaryRecorded);
        uint rec = bus.Read(Registers.Record);
        Assert.Equal(10u, rec & 0xFFFF);
        Assert.Equal((uint)DecisionKind.Accept, (rec >> 16) & 3);
        bus.PopRecord();
        rec = bus.Read(Registers.Record);
        Assert.Equal(11u, rec & 0xFFFF);
        Assert.Equal((uint)DecisionKind.Constrain, (rec >> 16) & 3);
    }

    [Fact]
    public void QueueOverflowDegradesTheGovernorDecision()
    {
        var bus = NewChip();
        Configure(bus);
        FreshSamples(bus, 1);
        bus.Write(Registers.FaultInject, 1);           // hold drain
        ulong now = bus.ReadNowNs();
        for (uint k = 0; k < 6; k++) { bus.StreamSample(new SensorSample(0, 10 + k, now, 1, true, true)); bus.Idle(1); }
        var st = bus.ReadStatus();
        Assert.True(st.Sources[0].OverflowLatched);
        Assert.Equal(4, st.Sources[0].QueueDepth);
        bus.Write(Registers.FaultInject, 0);
        bus.Heartbeat();
        bus.TakeSnapshot();
        bus.SubmitIntent(30, true, false, ReasonCodes.PolicyBase);
        st = bus.ReadStatus();
        Assert.Equal(FabricValidity.Degraded, st.Ingress);
        Assert.Equal(DecisionKind.Degraded, st.DecisionKind);
        Assert.Equal(ReasonCodes.StateDegraded, st.DecisionReason);
    }

    [Fact]
    public void MissedHeartbeatLatchesRejectUntilReset()
    {
        var bus = NewChip();
        Configure(bus);
        bus.Write(Registers.HbMaxCycles, 50);
        bus.Heartbeat();
        bus.Idle(100);
        bus.Heartbeat();                                // too late; fault stays latched
        var st = bus.ReadStatus();
        Assert.False(st.SupervisorHealthy);
        Assert.Equal(2, st.FaultFlags & 2);
        bus.SubmitIntent(20, true, false, ReasonCodes.PolicyBase);
        Assert.Equal(DecisionKind.Reject, bus.ReadStatus().DecisionKind);
    }

    [Fact]
    public void PartialStrobeWriteIsRefused()
    {
        var bus = NewChip();
        Assert.Equal(2, bus.Write(Registers.MaxStateAgeNs, 1, strobe: 0x3));
        Assert.Equal(0u, bus.Read(Registers.MaxStateAgeNs));
    }

    [Fact]
    public void NoRegisterWriteReachesTheBoundary()
    {
        var bus = NewChip();
        Configure(bus);
        for (int a = 0; a < 256; a += 4)
            if (a != Registers.Ctrl && a != Registers.FaultInject) bus.Write((byte)a, 0xFFFF_FFFF);
        Assert.Equal(0u, bus.Read(Registers.BoundaryRecorded));
    }
}
