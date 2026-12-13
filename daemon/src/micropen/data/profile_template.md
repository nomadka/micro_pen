---
# micro pen core profile
# Everything in this block is a fact. A fact can be a plain value, or a
# mapping with `value`, `source`, `sensitivity` and `confirm`.
schema: micro-pen/profile@1
locale: en-GB

identity:
  name:
    given: ""
    middle: ""
    family: ""
    suffix: ""
    preferred: ""
    order: given-family      # or family-given
  honorific: ""              # Mr, Ms, Mx, Dr ...
  gender: ""                 # female | male | nonbinary | undisclosed
  date_of_birth: ""          # YYYY-MM-DD
  nationality: ""            # e.g. GB

contact:
  email: ""
  phone: ""                  # include the country code, e.g. +44 7700 900123
  website: ""

address:
  line1: ""
  line2: ""
  city: ""
  state: ""
  postcode: ""
  country: ""                # two-letter code, e.g. GB

work:
  current_employer: ""
  current_title: ""

# Optional aliases for forms with limited options.
choice_maps:
  gender:
    female: [Female, Woman, F]
    male: [Male, Man, M]
    nonbinary: [Non-binary, Other]
    undisclosed: [Prefer not to say, Prefer not to answer]

# References only. micro pen never copies files into its data directory.
documents: []

# You can add a sensitivity tier and a source to any fact:
#
# identity:
#   date_of_birth:
#     value: 1990-04-12
#     source: passport.pdf
#     sensitivity: high
#     confirm: each_use
---

## About me

Write a short paragraph about yourself in your own words. It is used only for
fields like "About you" or "Bio", and it stays on this computer.
