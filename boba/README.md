# Lord Boba

My profile picture, in 3D. The card on my profile shows one of five moods, picked every six hours from my contribution graph:

| Mood | When |
| --- | --- |
| napping | nothing for four days or more |
| daydreaming | nothing for two or three days |
| curious | a light day |
| focused | a normal day, at least my median for the year |
| thrilled | a day in my top 10% |

`mood.py` picks the mood and copies that card from `cards/` to `now-light.svg` and `now-dark.svg`. The workflow commits only when the mood changes.

## Changing him

```sh
cd boba/src
pip install bpy pillow numpy                # Blender as a Python module
python model.py thrilled --out frames       # render a mood; do this for all five
python model.py focused --face locked       # and one of his focused faces; do this for each one in PHRASES
python card.py --frames frames              # pack them into ../cards
python ../mood.py --mood thrilled           # show one
```

- `fluid.py`: how he moves, and the sloshing tea and pearls. Run it alone to see how high the waves go.
- `model.py`: the cup, crown, faces and lights.
- `card.py`: the words, colors and speech bubbles. `PHRASES` is what he cycles through while focused, and the face for each. All five moods' frames are needed to change these.

## Credits

The idea, the moods and the way they are read from the graph come from [Mochi](https://github.com/sohamd22/mochi-github) by Soham Daga (MIT, see `MOCHI-LICENSE`). The font is [Figtree](https://github.com/erikdkennedy/figtree) (SIL OFL, see `src/Figtree-OFL.txt`).
