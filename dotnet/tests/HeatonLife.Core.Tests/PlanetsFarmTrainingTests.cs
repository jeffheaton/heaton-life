using HeatonLife.Planet;
using Xunit;

namespace HeatonLife.Tests
{
    public class PlanetsFarmTrainingTests
    {
        private const long Year = 500;
        private const double Replacements = .0625 * (.05 - .03);
        private const double Tuition = .04 * Replacements;

        private static (PlanetsSettlement town, PlanetsSettlement peer) Town(bool connected = true)
        {
            var town = new PlanetsSettlement(0, 0, 1, "Birds")
            {
                Stock = 1,
                TrainedHelpers = .0625,
                CurrentLevel = 9,
                ProductiveHarvests = 2,
                Nursery = .1,
                ManagedHarvest = .1,
                Labor = .1,
                Reserve = .2,
                Apprentices = 2 * Replacements
            };
            town.Industry.OpenSurvey(town, 9, Year);
            var peer = new PlanetsSettlement(1, 1, 1, "Birds") { Stock = 1 };
            if (connected)
            {
                peer.Industry.OpenSurvey(peer, 9, Year);
                PlanetsIndustry.OperateDistrictLink(town.Industry, peer.Industry);
            }
            Assert.Equal(connected, town.Industry.PortOperating);
            return (town, peer);
        }

        [Fact]
        public void TwoClassesCanPayForReinforcementButTheLessonStillExpires()
        {
            var (town, peer) = Town();
            var (offline, _) = Town(false);
            var (noStudents, _) = Town();
            noStudents.Industry.RegionalPort!.Students = 0;
            foreach (var site in new[] { town, offline, noStudents }) site.RenewFarming(Year, peer: peer);

            // At exactly two classes the chance of missing the skill drops from 1/5 to 1/25.
            Assert.Equal(21970L, offline.FarmLapse);
            Assert.Equal(108021L, town.FarmLapse);
            Assert.Equal(.03295, offline.RenewalSurplus, 12);
            Assert.Equal(Tuition, offline.RenewalSurplus - town.RenewalSurplus, 12);
            Assert.Equal(offline.RenewalSurplus, noStudents.RenewalSurplus);
            Assert.Equal(offline.FarmLapse, noStudents.FarmLapse);
        }

        [Theory]
        [InlineData(0, 21970)]
        [InlineData(.5, 27348)]
        [InlineData(1, 43483)]
        [InlineData(1.5, 70373)]
        [InlineData(3, 108021)]
        public void RemoteInstructorsAreLimitedByTheirOwnMaintenance(double cohorts, long due)
        {
            var (town, peer) = Town();
            var port = peer.Industry.RegionalPort!;
            port.Technicians = port.FittingTime + cohorts * Replacements;
            town.RenewFarming(Year, peer: peer);
            Assert.Equal(due, town.FarmLapse);
            Assert.Equal(.03295 - (cohorts > 0 ? Tuition : 0), town.RenewalSurplus, 12);
        }

        [Fact]
        public void AnUnavailablePartnerCannotTeach()
        {
            var (town, peer) = Town();
            peer.Industry.RegionalPort!.PaidPower = 0;
            town.RenewFarming(Year, peer: peer);
            Assert.Equal(21970L, town.FarmLapse);
            Assert.Equal(.03295, town.RenewalSurplus, 12);
        }

        [Fact]
        public void APartialSecondClassCannotHireNetworkInstructors()
        {
            var (town, peer) = Town();
            town.Apprentices = 1.999 * Replacements;
            town.RenewFarming(Year, peer: peer);
            Assert.Equal(.03295, town.RenewalSurplus, 12);
            Assert.Equal(21953L, town.FarmLapse);
        }

        [Fact]
        public void ReinforcementMustLeaveMoreThanTheMinimumFarmSurplus()
        {
            var (town, peer) = Town();
            // After two tuition payments the farm would have exactly .01 left.
            town.FieldTending = .4 * town.ManagedHarvest - (.007 + 2 * Tuition + .01);
            town.RenewFarming(Year, peer: peer);
            Assert.Equal(.01 + Tuition, town.RenewalSurplus, 12);
            Assert.Equal(21970L, town.FarmLapse);

            town.FieldTending -= .00001;
            town.RenewFarming(Year, peer: peer);
            Assert.Equal(.01001, town.RenewalSurplus, 12);
            Assert.Equal(108021L, town.FarmLapse);
        }
    }
}
