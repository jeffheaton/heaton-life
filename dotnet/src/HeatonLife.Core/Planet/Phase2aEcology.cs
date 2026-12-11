using System;

namespace HeatonLife.Planet
{
    /// <summary>Simultaneous Phase 2a food, redox, movement and opportunity rates on a P012 planet.</summary>
    public sealed class Phase2aEcology
    {
        private readonly PlanetConfig config;
        private readonly Phase2aLaws law;
        internal Phase2aMembranePolicy MembranePolicy { get; }
        private readonly Phase2aCellFormPolicy cellForm;
        private readonly int n;
        private readonly Physics.FixedForcing? steadyClimate;
        /// <summary>When true, identical state gives identical rates at any age.</summary>
        public bool TimeInvariantForcing => steadyClimate != null;
        public bool[] Land { get; }
        private readonly int[][] neighbors;
        private readonly double[][] weights;
        private readonly double[] x, y, z, cover, total, wetness, nursery, theta, chemical, light;
        private readonly double[][] request, partner, host, hostRequest, delivered;
        private readonly double[] preyPool, pressure, permeable, tight;
        private const int SizeRanks = 5;
        private const int SizeAndFormClasses = 3 * SizeRanks;
        private readonly int[] activePreyClasses = new int[SizeAndFormClasses], habitatOwners = new int[200];
        private int activePreyClassCount;
        private readonly int handlingStride;
        private int[] preyClass = Array.Empty<int>();
        private readonly bool sizeLimitedPredation;
        private int[] sameHabitat = Array.Empty<int>();
        private bool consumers, hosts, organic;
        private int[] activeCells = Array.Empty<int>(), activeEnd = Array.Empty<int>();
        private int[] keys = Array.Empty<int>();
        private Phase2aTrait[] traits = Array.Empty<Phase2aTrait>();
        private double[] capacity = Array.Empty<double>(), effectivePrey = Array.Empty<double>(),
            ownPressure = Array.Empty<double>(), handling = Array.Empty<double>();
        private static double Clip(double v) => Math.Max(0, Math.Min(1, v));

        public Phase2aEcology(PlanetConfig config, Phase2aLaws laws) : this(config, laws, Phase2aMembranePolicy.Inherited, Phase2aCellFormPolicy.TissueWithoutVeto, sizeLimitedPredation: true) { }

        internal Phase2aEcology(PlanetConfig config, Phase2aLaws laws, Phase2aMembranePolicy membranePolicy, Phase2aCellFormPolicy cellForm, bool sizeLimitedPredation)
        {
            MembranePolicy = membranePolicy;
            this.cellForm = cellForm;
            this.sizeLimitedPredation = sizeLimitedPredation;
            handlingStride = sizeLimitedPredation ? SizeAndFormClasses : 9;
            if (config == null || laws == null) throw new ArgumentNullException();
            this.config = config = config.Clone();
            Physics.Validate(config);
            law = laws.Snapshot();
            n = checked(config.bands * config.sectors);
            Land = new bool[n]; neighbors = new int[n][]; weights = new double[n][];
            x = new double[n]; y = new double[n]; z = new double[n];
            cover = new double[n]; total = new double[n]; wetness = new double[n]; nursery = new double[n];
            theta = new double[n]; chemical = new double[n]; light = new double[n];
            request = Pair(); partner = Pair(); host = Pair(); hostRequest = Pair(); delivered = Pair();
            preyPool = new double[handlingStride * n]; pressure = new double[handlingStride * n];
            permeable = new double[n]; tight = new double[n];
            var opening = Physics.Forcing(config, 0, cover, config.water_inventory);
            if (config.moons.Count == 0 && config.formation_heat_k == 0)
                steadyClimate = new Physics.FixedForcing(config, opening);
            double film = Math.Min(.005, .1 * config.water_inventory) + 1e-7;
            double longitudeSpan = 2 * Math.PI / config.sectors, omega = 4 * Math.PI / n;
            for (int i = 0; i < n; i++)
            {
                Land[i] = opening.water_depth_km[i] <= film;
                double longitude = longitudeSpan * (i % config.sectors + .5);
                y[i] = 2 * (i / config.sectors + .5) / config.bands - 1;
                double cosine = Math.Sqrt(1 - y[i] * y[i]);
                x[i] = cosine * DetMath.Cos(longitude); z[i] = cosine * DetMath.Sin(longitude);
            }
            for (int i = 0; i < n; i++)
            {
                neighbors[i] = Physics.Neighbors(config, i); weights[i] = new double[neighbors[i].Length];
                int row = i / config.sectors;
                double low = 2.0 * row / config.bands - 1, high = 2.0 * (row + 1) / config.bands - 1;
                double meridian = DetMath.Asin(high) - DetMath.Asin(low);
                for (int f = 0; f < neighbors[i].Length; f++)
                {
                    int j = neighbors[i][f];
                    double boundary = j < i ? low : high;
                    double face = f < 2 ? meridian : longitudeSpan * Math.Sqrt(1 - boundary * boundary);
                    weights[i][f] = face / (omega * Distance(i, j));
                }
            }
        }

        public double Distance(int a, int b) => a == b ? 0 : DetMath.Acos(Math.Max(-1, Math.Min(1,
            x[a] * x[b] + y[a] * y[b] + z[a] * z[b])));

        private double[][] Pair() => new[] { new double[n], new double[n] };
        private static void Zero(double[] a) => Array.Clear(a, 0, a.Length);
        private static void Zero(double[][] a) { Zero(a[0]); Zero(a[1]); }

        private void SetKeys(int[] current)
        {
            if (ReferenceEquals(keys, current)) return;
            if (keys.Length != current.Length)
            {
                int size = checked(current.Length * n);
                capacity = new double[size]; effectivePrey = new double[size];
                ownPressure = new double[size]; handling = new double[current.Length * handlingStride];
                preyClass = new int[current.Length];
                traits = new Phase2aTrait[current.Length]; sameHabitat = new int[current.Length];
                activeCells = new int[size]; activeEnd = new int[current.Length];
            }
            keys = current;
            int activeMask = 0;
            consumers = hosts = organic = false;
            Array.Fill(habitatOwners, -1);
            for (int k = 0; k < keys.Length; k++)
            {
                var t = traits[k] = Phase2aTrait.Decode(keys[k]);
                int habitatKey = (((Phase2aTrait.Digit(keys[k], 6) * 5 + Phase2aTrait.Digit(keys[k], 7)) * 2
                    + (t.Appendage == 3 ? 1 : 0)) * 2 + (t.Support == 3 ? 1 : 0)) * 2 + (t.WaterDependent ? 1 : 0);
                sameHabitat[k] = habitatOwners[habitatKey];
                if (sameHabitat[k] < 0) habitatOwners[habitatKey] = k;
                int sizeRank = (int)(4 * t.Size);
                int formRank = (int)(2 * t.Z);
                preyClass[k] = sizeLimitedPredation ? formRank * SizeRanks + sizeRank : t.DefenseBin;
                activeMask |= 1 << preyClass[k];
                consumers |= t.Energy == 2;
                hosts |= t.Host && t.Energy < 2; organic |= t.Host || t.Energy > 1;
                double leverage = 1 + t.Size + law.Beta * t.WorkSupport;
                for (int c = 0; c < handlingStride; c++)
                {
                    int preySize = c % SizeRanks;
                    int defense = sizeLimitedPredation ? preySize + 2 * (c / SizeRanks) : c;
                    double ease = leverage / (leverage + defense * .25);
                    // Each larger size rank halves what a single-celled predator can handle.
                    if (sizeLimitedPredation && t.Cell < 3 && preySize > sizeRank)
                        ease /= 1 << (preySize - sizeRank);
                    handling[k * handlingStride + c] = ease;
                }
            }
            // Preserve historical defense order and visit equal defenses by increasing prey size.
            activePreyClassCount = 0;
            for (int defense = 0; defense < 9; defense++)
            {
                if (!sizeLimitedPredation)
                {
                    if ((activeMask & (1 << defense)) != 0) activePreyClasses[activePreyClassCount++] = defense;
                    continue;
                }
                for (int form = 2; form >= 0; form--)
                {
                    int size = defense - 2 * form;
                    if (size < 0 || size >= SizeRanks) continue;
                    int c = form * SizeRanks + size;
                    if ((activeMask & (1 << c)) != 0) activePreyClasses[activePreyClassCount++] = c;
                }
            }
        }

        public void Evaluate(Phase2aState state, double midpointMyr, Phase2aFlux flux)
        {
            SetKeys(state.Keys);
            double[] gross = flux.GrossFood, upkeep = flux.Upkeep, eaten = flux.PredationLoss, donated = flux.PartnerDonation;
            Zero(total); Zero(cover); Zero(request);
            if (hosts) { Zero(partner); Zero(host); Zero(hostRequest); Zero(delivered); }
            if (consumers) { Zero(preyPool); Zero(pressure); }
            Zero(gross); Zero(upkeep); Zero(eaten); Zero(flux.Z); Zero(flux.BodyOut);
            Zero(flux.B); Zero(flux.Intake); Zero(flux.NutrientOut); Zero(flux.Bud); Zero(donated);
            flux.BudRate = flux.OriginRate = 0;
            flux.BoundEnergyNet = flux.RedoxNet = 0;
            flux.ChemicalIncident = flux.ChemicalAllocated = flux.ChemicalStored = flux.ChemicalSpilled = flux.ChemicalLeaked = 0;
            double viable = law.Viable, K = law.K, ox = state.O / (K + state.O);
            bool hasCover = false;
            for (int k = 0; k < traits.Length; k++)
            {
                var t = traits[k]; int start = k * n, end = start;
                for (int i = 0; i < n; i++)
                {
                    double b = state.B[start + i];
                    if (b == 0) continue;
                    activeCells[end++] = i;
                    total[i] += b;
                    if (t.Energy == 1 && !t.Host) { cover[i] += b; hasCover |= b > 0; }
                    if (!hosts || b < viable || t.Energy > 1) continue;
                    if (t.SinglePrimary) partner[t.Energy][i] += b;
                    if (t.Host) host[t.Energy][i] += b;
                }
                activeEnd[k] = end;
            }
            for (int i = 0; i < n; i++) cover[i] /= K + cover[i];
            var climate = flux.Climate;
            if (steadyClimate != null) steadyClimate.Sample(cover, hasCover, CarbonCycle.Warming(state.C), climate);
            else climate = flux.Climate = Physics.Forcing(config, (long)Math.Floor(midpointMyr * 1e6),
                cover, config.water_inventory, CarbonCycle.Warming(state.C));
            flux.CarbonSource = CarbonCycle.Outgassing(config);
            flux.CarbonSink = CarbonCycle.Weathering(config, climate, state.C);
            for (int i = 0; i < n; i++)
            {
                double wet = climate.wet[i];
                double temp = theta[i] = Clip((climate.temperature_k[i] - 279) / 88);
                permeable[i] = (2 - temp) / (1 + temp); tight[i] = (1 + temp) / (2 - temp);
                wetness[i] = Land[i] ? Clip(wet / .2) : wet;
                nursery[i] = wet;
                if (Land[i]) foreach (int j in neighbors[i])
                    if (!Land[j]) nursery[i] = Math.Max(nursery[i], climate.wet[j]);
                double energy = law.G * K * Clip(1 - climate.ice_fraction[i] - climate.vapor_fraction[i]);
                chemical[i] = energy * config.geological_activity * climate.mixing[i];
                light[i] = energy * climate.light[i];
                flux.D[i] = flux.DebrisOut[i] = law.M * state.Y[i];
                flux.Y[i] = organic && flux.D[i] == 0 ? 0 : -flux.D[i];
                flux.BoundEnergyNet -= law.M * state.Y[i];
            }
            double twice = DetMath.Pow(2, law.Gamma);
            for (int k = 0; k < traits.Length; k++)
            {
                var t = traits[k]; int start = k * n;
                double aerobic = DetMath.Pow(1 + law.Chi * t.Z * ox, law.Gamma);
                double bill = law.M * (1 + t.Size + t.Z + t.Cooperation + t.Learning + t.FeatureCost);
                if (sameHabitat[k] >= 0) Array.Copy(flux.Habitat, sameHabitat[k] * n, flux.Habitat, start, n);
                else for (int i = 0; i < n; i++)
                {
                    double qwet = wetness[i];
                    if (Land[i] && t.Support == 3) qwet = 1 - (1 - qwet) * (1 - qwet);
                    double delta = theta[i] - t.Thermal;
                    double mismatch = t.Appendage == 3 ? (delta > 0 ? 2 * delta : -.5 * delta) : Math.Abs(delta);
                    double h = qwet * (Land[i] ? t.LandAffinity : 1 - t.LandAffinity) * Math.Max(0, 1 - mismatch / law.WT);
                    if (Land[i] && t.WaterDependent) h *= nursery[i];
                    flux.Habitat[start + i] = h;
                }
                for (int pos = start; pos < activeEnd[k]; pos++)
                {
                    int i = activeCells[pos], a = start + i; double bi = state.B[a], h = flux.Habitat[a];
                    double membrane = t.Membrane == 0 ? permeable[i] : t.Membrane == 1 ? tight[i] : 1;
                    double q = capacity[a] = law.G * bi * h * membrane * aerobic;
                    upkeep[a] = bi * bill;
                    double body = bi;
                    if (hosts && t.SinglePrimary && bi >= viable && host[t.Energy][i] > 0)
                    {
                        double hb = host[t.Energy][i];
                        body /= 1 + hb / (K + hb);
                    }
                    effectivePrey[a] = body;
                    if (consumers) preyPool[preyClass[k] * n + i] += body;
                    double food = 0;
                    if (t.Energy < 2)
                    {
                        if (t.Host)
                        {
                            double mass = partner[t.Energy][i];
                            food = q * mass / (K + mass);
                            hostRequest[t.Energy][i] += food;
                        }
                        else
                        {
                            food = q * state.D[i] / (K + state.D[i]);
                            if (t.Energy == 1 && t.Support == 1) food *= twice;
                            request[t.Energy][i] += food;
                        }
                    }
                    else if (t.Energy == 3) food = q * state.Y[i] / (K + state.Y[i]) * (t.Support == 2 ? twice : 1);
                    gross[a] = food;
                }
            }

            if (consumers) CatchPrey(gross);
            for (int i = 0; i < n; i++)
            {
                double spent = Math.Min(chemical[i], request[0][i]);
                double charge = !Land[i] && climate.wet[i] > 0 ? chemical[i] - spent : 0;
                double storage = charge - law.M * state.Jbuf[i];
                flux.Jbuf[i] = state.Jbuf[i] >= 2 * viable && storage > 0 || state.Jbuf[i] <= 0 && storage < 0 ? 0 : storage;
                double leak = law.M * state.Jbuf[i], stored = flux.Jbuf[i] + leak;
                flux.ChemicalIncident += chemical[i]; flux.ChemicalAllocated += spent;
                flux.ChemicalLeaked += leak; flux.ChemicalStored += stored;
                flux.ChemicalSpilled += Math.Max(0, chemical[i] - spent - stored);
                double u = config.geological_activity * climate.mixing[i];
                flux.Origin[i] = !Land[i] && climate.wet[i] > 0 && chemical[i] > 0 && state.D[i] >= 2 * viable &&
                    state.Jbuf[i] >= 2 * viable ? law.Lo / n * climate.wet[i] * (u / (1 + u)) * (state.D[i] / (K + state.D[i])) : 0;
                flux.OriginRate += flux.Origin[i];
                request[0][i] = request[0][i] > 0 ? spent / request[0][i] : 0;
                request[1][i] = request[1][i] > 0 ? Math.Min(1, light[i] / request[1][i]) : 0;
            }
            for (int k = 0; k < traits.Length; k++)
            {
                var t = traits[k]; int start = k * n;
                for (int pos = start; pos < activeEnd[k]; pos++)
                {
                    int i = activeCells[pos], a = start + i;
                    eaten[a] = consumers ? effectivePrey[a] * Math.Max(0, pressure[preyClass[k] * n + i] -
                        (t.Energy == 2 ? ownPressure[a] * handling[handlingStride * k + preyClass[k]] : 0)) : 0;
                    if (t.Energy > 1 || t.Host) continue;
                    gross[a] *= request[t.Energy][i];
                    double intake = gross[a] * law.Eta;
                    flux.NutrientOut[i] += intake;
                    if (hosts && t.SinglePrimary && state.B[a] >= viable && hostRequest[t.Energy][i] > 0)
                    {
                        double donation = Math.Min(Math.Max(0, intake - upkeep[a] - eaten[a]),
                            hostRequest[t.Energy][i] * state.B[a] / partner[t.Energy][i]);
                        donated[a] = donation; delivered[t.Energy][i] += donation;
                    }
                }
            }
            double redox = 0, oxygenReleased = 0, oxygenUsed = 0, primary = 0, bodyCosts = 0;
            for (int k = 0; k < traits.Length; k++)
            {
                var t = traits[k]; int start = k * n;
                for (int pos = start; pos < activeEnd[k]; pos++)
                {
                    int i = activeCells[pos], a = start + i; double food = gross[a];
                    if (t.Energy < 2 && t.Host) food = hostRequest[t.Energy][i] > 0 ?
                        delivered[t.Energy][i] * (food / hostRequest[t.Energy][i]) : 0;
                    gross[a] = food;
                    double intake = flux.Intake[a] = law.Eta * food;
                    if (t.Host || t.Energy > 1) flux.Y[i] += food - intake;
                    if (t.Energy == 3) { flux.Y[i] -= food; flux.DebrisOut[i] += food; }
                    if (t.Energy < 2 && !t.Host) primary += intake;
                    bodyCosts += upkeep[a];
                    if (t.Energy == 1 && !t.Host) { redox += intake; oxygenReleased += intake; }
                    oxygenUsed += upkeep[a] * t.Z * ox;
                    redox -= upkeep[a] * t.Z * ox;
                    flux.D[i] += upkeep[a];
                    double loss = flux.BodyOut[a] = upkeep[a] + eaten[a] + donated[a];
                    flux.B[a] = flux.Z[a] = intake - loss;
                }
            }
            for (int i = 0; i < n; i++) flux.D[i] -= flux.NutrientOut[i];
            flux.O = redox / n - (1 + config.geological_activity) * state.O / law.TauO;
            flux.BoundEnergyNet += primary - bodyCosts;
            flux.RedoxNet = (oxygenReleased - oxygenUsed) / n - (1 + config.geological_activity) * state.O / law.TauO;
            MoveAndBud(state, flux);
        }

        // Each prey class has one handling factor for a given predator.
        // Keep each individual's shelter and remove the predator's own biomass before allocating catch.
        private void CatchPrey(double[] gross)
        {
            for (int k = 0; k < traits.Length; k++)
            {
                var t = traits[k]; if (t.Energy != 2) continue;
                int start = k * n;
                for (int pos = start; pos < activeEnd[k]; pos++)
                {
                    int i = activeCells[pos], a = start + i;
                    if (capacity[a] == 0) { ownPressure[a] = 0; continue; }
                    double edible = 0;
                    for (int bin = 0; bin < activePreyClassCount; bin++)
                    {
                        int c = activePreyClasses[bin];
                        double others = preyPool[c * n + i] - (c == preyClass[k] ? effectivePrey[a] : 0);
                        edible += Math.Max(0, others) * handling[k * handlingStride + c];
                    }
                    double factor = ownPressure[a] = capacity[a] / (law.K + edible);
                    gross[a] = factor * edible;
                    for (int bin = 0; bin < activePreyClassCount; bin++)
                    {
                        int c = activePreyClasses[bin];
                        pressure[c * n + i] += factor * handling[k * handlingStride + c];
                    }
                }
            }
        }

        private void MoveAndBud(Phase2aState state, Phase2aFlux flux)
        {
            double b = law.Viable;
            for (int k = 0; k < traits.Length; k++)
            {
                var t = traits[k]; int start = k * n;
                double waterMobility = 1 + t.Mobility(false), landMobility = 1 + t.Mobility(true);
                for (int pos = start; pos < activeEnd[k]; pos++)
                {
                    int i = activeCells[pos], a = start + i; double mass = state.B[a];
                    if (mass <= b) continue;
                    double nbr = 0, moving = law.Dm * (mass - b);
                    for (int f = 0; f < neighbors[i].Length; f++)
                    {
                        int j = neighbors[i][f], dest = start + j;
                        nbr += state.B[dest];
                        double transfer = moving * (Land[j] ? landMobility : waterMobility) * flux.Habitat[dest] * weights[i][f];
                        flux.B[a] -= transfer; flux.B[dest] += transfer;
                        flux.BodyOut[a] += transfer;
                    }
                    if (mass >= 2 * b && flux.Habitat[a] > 0)
                        flux.Bud[a] = law.Lv / n * mass / (law.K + total[i]) * flux.Habitat[a]
                            * mass / (mass + nbr / neighbors[i].Length);
                }
            }
            // The persistent clock samples cells first, then the canonical key within its cell.
            for (int i = 0; i < n; i++)
                for (int k = 0; k < traits.Length; k++) flux.BudRate += flux.Bud[k * n + i];
        }

        public int Founder(int cell, Phase2aFlux flux, double membraneMark) =>
            Phase2aTrait.Origin(Clip((flux.Climate.temperature_k[cell] - 279) / 88), membraneMark);

        public int Propose(int key, int cell, Phase2aState state, Phase2aFlux flux, int speciesIndex, Func<double> draw)
        {
            bool ocean = !Land[cell] && flux.Climate.wet[cell] > 0;
            bool moist = Land[cell] && flux.Climate.wet[cell] > 0, ground = Land[cell];
            foreach (int j in neighbors[cell])
            {
                ocean |= !Land[j] && flux.Climate.wet[j] > 0;
                moist |= Land[j] && flux.Climate.wet[j] > 0; ground |= Land[j];
            }
            double incident = flux.Climate.light[cell] * (1 - flux.Climate.ice_fraction[cell] - flux.Climate.vapor_fraction[cell]);
            return Phase2aTrait.Decode(key).Mutation(draw, state.O / (law.K + state.O), flux.Z[speciesIndex * n + cell],
                incident > 0, state.Y[cell] > 0, ocean, moist, ground, MembranePolicy, cellForm);
        }
    }
}
