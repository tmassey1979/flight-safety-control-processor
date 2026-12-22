using Fscp.ChipEmulator;
using Xunit;

// The app's CHIP tab drives ChipBenchSession; these tests pin down what each bench fault does
// on the emulated chip (FSCP-F-002, FSCP-F-004, FSCP-F-005, FSCP-F-006, FSCP-S-001).
public class ChipBenchSessionTests
{
    private static BenchFrame Run(ChipBenchSession s, int ticks)
    {
        BenchFrame f = s.Step();
        for (int k = 1; k < ticks; k++) f = s.Step();
        return f;
    }

    [Fact]
    public void NominalBenchAcceptsAndRecords()
    {
        var s = new ChipBenchSession();
        var f = Run(s, 5);
        Assert.True(f.Status.SupervisorHealthy);
        Assert.Equal(FabricValidity.Valid, f.Status.Ingress);
        Assert.Equal(DecisionKind.Accept, f.Status.DecisionKind);
        Assert.NotEmpty(f.Records);
        Assert.Equal(DecisionKind.Accept, f.Records[0].Kind);
        Assert.InRange(f.Cycle, 5UL * 2_500, 5UL * 2_500 + 200);
    }

    [Fact]
    public void NotPermittedIntentIsRejectedAndNotRecorded()
    {
        var s = new ChipBenchSession();
        Run(s, 2);
        s.Intent = BenchIntent.NotPermitted;
        var f = Run(s, 2);
        Assert.Equal(DecisionKind.Reject, f.Status.DecisionKind);
        Assert.Equal(BoundaryStatus.NotPermitted, f.Status.LastBoundaryResult);
        Assert.Equal(2u, f.Status.BoundaryRecorded);
    }

    [Fact]
    public void DroppedImuGoesStaleAndDegradesDecision()
    {
        var s = new ChipBenchSession();
        Run(s, 2);
        s.SetFault(BenchFault.DropImu, true);
        var f = Run(s, 4);
        Assert.NotEqual(SourceValidity.Valid, f.Status.Sources[0].Validity);
        Assert.NotEqual(FabricValidity.Valid, f.Status.Ingress);
        Assert.NotEqual(DecisionKind.Accept, f.Status.DecisionKind);
    }

    [Fact]
    public void CorruptGnssIsRejectedByValidator()
    {
        var s = new ChipBenchSession();
        Run(s, 2);
        s.SetFault(BenchFault.CorruptGnss, true);
        var f = Run(s, 3);
        Assert.True(f.Status.SamplesRejected >= 3);
        Assert.NotEqual(SourceValidity.Valid, f.Status.Sources[1].Validity);
    }

    [Fact]
    public void StoppedHeartbeatLatchesSupervisorFaultUntilPowerCycle()
    {
        var s = new ChipBenchSession();
        Run(s, 2);
        s.SetFault(BenchFault.StopHeartbeat, true);
        var f = Run(s, 3);
        Assert.False(f.Status.SupervisorHealthy);
        Assert.Equal(DecisionKind.Reject, f.Status.DecisionKind);
        Assert.Equal(ReasonCodes.SupervisorUnhealthy, f.Status.DecisionReason);
        s.SetFault(BenchFault.StopHeartbeat, false);
        Assert.False(Run(s, 2).Status.SupervisorHealthy); // sticky
        s.PowerCycle();
        Assert.True(Run(s, 2).Status.SupervisorHealthy);
    }

    [Fact]
    public void HeldDrainOverflowsQueues()
    {
        var s = new ChipBenchSession();
        Run(s, 2);
        s.SetFault(BenchFault.HoldDrain, true);
        var f = Run(s, 12);
        Assert.NotEqual(0, f.Status.OverflowLatchedMask);
        Assert.NotEqual(DecisionKind.Accept, f.Status.DecisionKind);
    }

    [Fact]
    public void UnknownSourceBurstIsCounted()
    {
        var s = new ChipBenchSession();
        Run(s, 1);
        s.InjectUnknownSourceBurst();
        var f = s.Step();
        Assert.Equal(4u, f.Status.UnknownSourcePushes);
        Assert.Contains(f.Registers, r => r.Name == "UnknownSourcePushes" && r.Value == 4);
    }
}
