"""Optional FASHN v1.5 adapter for research and evaluation."""

import argparse
import os

from PIL import Image


def main():
    if os.getenv("FASHN_EVALUATION_ONLY") != "1":
        raise SystemExit("Enable FASHN_EVALUATION_ONLY for research or evaluation.")
    from fashn_vton import TryOnPipeline

    arguments = argparse.ArgumentParser()
    arguments.add_argument("--person", required=True)
    arguments.add_argument("--garment", required=True)
    arguments.add_argument("--category", required=True)
    arguments.add_argument("--photo-type", required=True)
    arguments.add_argument("--output", required=True)
    args = arguments.parse_args()
    num_timesteps = int(os.getenv("FASHN_NUM_TIMESTEPS", "30"))
    if num_timesteps < 1:
        raise SystemExit("FASHN_NUM_TIMESTEPS must be a positive integer.")
    pipeline = TryOnPipeline(weights_dir=os.environ["FASHN_WEIGHTS_DIR"])
    with Image.open(args.person) as person, Image.open(args.garment) as garment:
        result = pipeline(
            person_image=person.convert("RGB"), garment_image=garment.convert("RGB"),
            category=args.category, garment_photo_type=args.photo_type,
            num_samples=1, num_timesteps=num_timesteps,
        )
    result.images[0].save(args.output)


if __name__ == "__main__":
    main()
