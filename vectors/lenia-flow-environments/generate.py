"""Generate deterministic Flow-Lenia fixtures using the pinned upstream CPU implementation.

Pass a clean checkout of erwanplantec/FlowLenia as the first argument. This tool
does not import Heaton-Life. Only fixture parameters and initial data are supplied.
"""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import hashlib
import json
import sys
import struct
import os

revision = "dce428c6b0c5079a06e5606fb7b5ac1fe1323bc5"
source = Path(sys.argv[1]).resolve()
hashes = {
    "__init__.py": "f85ff5e275b8a7744955c26e8ba17d75e575294f144ec77b81515f74b094eae5",
    "flowlenia.py": "b57e2d8793e454979f55953804d8626f49cbbbf87d6b9c43ad43f4d4137c9ee7",
    "flowlenia_params.py": "6dc3d58361e16dc83597594344e313e530004f5c2263b3c18015c67ad419a95d",
    "reintegration_tracking.py": "ac79404e1781318e23409fcf39e1c1c5cb4db826cab5dfb7960d0d8ae88c10be",
    "simutils.py": "f5ee6bec6ffd365336d9a5b5f844a3071e7425c7a3cbcf4c2dd4117dd2b4ad64",
    "utils.py": "dcc868b723d9cf7e4c9c222457030e9d15d4de1583ab1520bd0c5e162b3de7d2",
    "vizutils.py": "b0c401902ab5d8675bb0bf0e91719dd493b0c82a678e9a3198ddfaf3ab5c784c",
}
for name, digest in hashes.items():
    if hashlib.sha256((source / "flowlenia" / name).read_bytes()).hexdigest() != digest:
        raise ValueError(f"Use the unmodified source at {revision}: {name}")
sys.path.insert(0, str(source))
os.environ["JAX_PLATFORMS"] = "cpu"
os.environ["JAX_ENABLE_X64"] = "true"
os.environ["MPLBACKEND"] = "Agg"


def main():
    import numpy as np
    import jax
    import jax.numpy as jnp
    import equinox as eqx
    import flowlenia.flowlenia as standard
    import flowlenia.flowlenia_params as embedded

    assert jax.default_backend() == "cpu" and jax.config.x64_enabled
    print("JAX", jax.__version__, "NumPy", np.__version__, "Equinox", eqx.__version__)
    key = jax.random.key(1)
    side = 64
    y, x = np.mgrid[0:side, 0:side]

    def field(value):
        return np.moveaxis(np.array(value, dtype="<f8"), -1, 0).tobytes()

    def put(path, data):
        z.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED)

    with ZipFile("plantec-fields.zip", "w") as z:
        for case in ("single", "coupled", "embedded", "boundary"):
            local = case == "embedded"
            channels = 2 if case in ("coupled", "embedded") else 1
            count = channels**2
            border = "wall" if case == "boundary" else "torus"
            edges = [(i // channels, i % channels) for i in range(count)]
            engine = embedded if local else standard
            cfg = engine.Config(
                X=side,
                Y=side,
                C=channels,
                k=count,
                dt=0.2,
                dd=3,
                sigma=0.65,
                border=border,
                c0=[s for s, d in edges],
                c1=[
                    [i for i, (_, d) in enumerate(edges) if d == c]
                    for c in range(channels)
                ],
            )
            if local:
                cfg = cfg._replace(mix_rule="softmax")
            model = (embedded.FlowLeniaParams if local else standard.FlowLenia)(
                cfg, key=key
            )
            weights = [
                (1.0, 0.5, 0.25),
                (0.5, 1.0, 0.75),
                (0.25, 0.75, 1.0),
                (1.0, 1.0, 0.25),
            ][:count]
            settings = dict(
                R=3.0,
                r=[1.0, 0.8, 0.7, 0.9][:count],
                m=[0.18, 0.12, 0.23, 0.17][:count],
                s=[0.082, 0.07, 0.064, 0.085][:count],
                a=[[0.25, 0.5, 0.75]] * count,
                b=weights,
                w=[[0.04] * 3] * count,
            )
            strengths = [1.0, 0.5, 0.75, 0.625][:count]
            if not local:
                settings["h"] = strengths
            for name, value in settings.items():
                model = eqx.tree_at(
                    lambda current: getattr(current, name), model, jnp.asarray(value)
                )
            state = model.initialize(key)
            # Deliberately asymmetric crops. The top seam and corners exercise the boundary rules.
            density = np.zeros((side, side, channels))
            density[..., 0] = 0.55 * ((x - 30) ** 2 + (y - 32) ** 2 <= 81) + 0.31 * (
                (x - 36) ** 2 + (y - 28) ** 2 < 25
            )
            density[0:4, 27:33, 0] = 0.76
            density[0, 0, 0] = 1.3
            if channels == 2:
                density[..., 1] = 0.71 * ((x - 38) ** 2 + (y - 33) ** 2 <= 64)
                density[23:32, 60:, 1] = 0.44
            if local:
                # Full support keeps the P comparison well conditioned near vacuum.
                density += 0.055
                p = np.where(
                    (x < 32)[..., None], np.array(strengths), np.array(strengths[::-1])
                )
                state = state._replace(P=jnp.asarray(p))
            state = state._replace(A=jnp.asarray(density))
            graph = [
                {
                    "source": s,
                    "destination": d,
                    "radius_scale": settings["r"][i],
                    "strength": strengths[i],
                    "mu": settings["m"][i],
                    "sigma": settings["s"][i],
                    "weights": ",".join(format(v, "g") for v in weights[i]),
                    "kernel_id": 2,
                    "growth_id": 2,
                }
                for i, (s, d) in enumerate(edges)
            ]
            if count == 1:
                rule = dict(
                    version=1,
                    radius=18,
                    dt=0.2,
                    **{
                        k: graph[0][k]
                        for k in ("mu", "sigma", "weights", "kernel_id", "growth_id")
                    },
                )
            else:
                rule = dict(
                    version=2, radius=18, dt=0.2, channels=channels, interactions=graph
                )
            payload = (
                field(state.A)
                + (field(state.P) if local else b"")
                + bytes(8 * (2 * side**2 + 2))
            )
            manifest = dict(
                version=3,
                family="lenia-flow",
                width=side,
                height=side,
                generation=0,
                start_generation=0,
                seed=0,
                rule=rule,
                theta=2 if local else channels,
                transport=dict(
                    profile="plantec",
                    boundary=border,
                    diffusion=1.0,
                    half_width=0.65,
                    cap=2.35,
                    mixing="softmax" if local else "none",
                ),
                events=[],
            )
            for group in ("state", "start"):
                manifest[group + "_sha256"] = hashlib.sha256(payload).hexdigest()
                manifest[group + "_length"] = len(payload)
            header = json.dumps(manifest, separators=(",", ":")).encode()
            put(
                case + ".hlenia",
                struct.pack("<8sI", b"HLENIA1\n", len(header)) + header + payload * 2,
            )
            before = density.sum((0, 1))
            for gen in range(11):
                if gen:
                    state = model(state)
                if gen in (0, 1, 5, 10):
                    current = np.asarray(state.A)
                    error = np.max(np.abs(current.sum((0, 1)) - before) / before)
                    assert (
                        np.isfinite(current).all()
                        and current.min() >= 0
                        and error <= 1e-9
                    )
                    put(f"{case}-{gen}.f64", field(current))
                    if local:
                        assert np.isfinite(state.P).all()
                        put(f"{case}-{gen}-p.f64", field(state.P))
                    print(case, gen, "max relative drift", error, flush=True)


if __name__ == "__main__":
    main()
