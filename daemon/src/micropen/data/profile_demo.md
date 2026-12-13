---
# Demo profile with fictional data. Safe to use for testing.
schema: micro-pen/profile@1
locale: en-GB

identity:
  name:
    given: Jane
    middle: Ann
    family: Doe
    suffix: ""
    preferred: Jan
    order: given-family
  honorific: Ms
  gender: female
  date_of_birth:
    value: 1990-04-12
    source: demo
    sensitivity: high
    confirm: each_use
  nationality: GB

contact:
  email: jane.doe@example.com
  phone: "+44 7700 900123"
  website: https://jane.example.com

address:
  line1: 12 Example Street
  line2: ""
  city: Bristol
  state: ""
  postcode: BS1 4AA
  country: GB

work:
  current_employer: Northwind Traders
  current_title: Data Analyst

choice_maps:
  gender:
    female: [Female, Woman, F]
    male: [Male, Man, M]
    nonbinary: [Non-binary, Other]
    undisclosed: [Prefer not to say, Prefer not to answer]

documents: []
---

## About me

Data analyst with five years of experience in retail and logistics. I enjoy
turning messy operational data into simple dashboards that people actually use.
