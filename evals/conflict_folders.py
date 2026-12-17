"""Labelled folders for testing the conflict detector.

`lease` and `equipment` were used while finishing the detector, and bugs they showed were fixed. `software`
and `venue` were written after that and run once, so they are the ones reported. In all four, every conflict
and trap was decided while writing the text.
"""

from clauselight.folders import Folder


def lease() -> Folder:
    files = {
        "Office Lease.pdf": [
            "# Office Lease",
            "This Lease is made on March 2, 2025 between Calder Point Properties LP (the \"Landlord\") and Fennimore Dental Group "
            "PLLC (the \"Tenant\") for Suite 410 at 88 Wharf Street, Portland, Maine (the \"Premises\").",
            "## 1. Premises and term",
            "1.1 The Premises contain 3,200 square feet.",
            "1.2 The term is sixty (60) months, beginning on May 1, 2025.",
            "1.3 The Tenant may extend the term once, for thirty-six (36) months, by written notice at least nine (9) months before "
            "the term ends.",
            "## 2. Rent",
            "2.1 Monthly base rent is $8,400, payable on the first day of each month.",
            "2.2 Rent not received within five (5) days of its due date carries a late charge of 4% of the amount due.",
            "2.3 Base rent rises by 3% on each anniversary of the start date.",
            "2.4 The Tenant has paid a security deposit of $16,800, which the Landlord will return within thirty (30) days after "
            "the Tenant moves out.",
            "## 3. Use and upkeep",
            "3.1 The Premises may be used only as a dental practice and offices.",
            "3.2 The Landlord will maintain the heating and cooling system at its own cost.",
            "3.3 The Tenant may not keep animals in the Premises, except service animals.",
            "3.4 The Tenant may not change the Premises without the Landlord's written consent, except for work costing less than "
            "$5,000 that does not affect the structure.",
            "## 4. Subletting",
            "4.1 The Tenant may not sublet any part of the Premises without the Landlord's written consent.",
            "## 5. General",
            "5.1 If this Lease and the Building Rules disagree, this Lease prevails.",
            "5.2 Parking is described in Exhibit C.",
            "Signed on March 2, 2025 by both parties."],
        "First Amendment to Lease.pdf": [
            "# First Amendment to Lease",
            "This Amendment is made on November 10, 2025 between Calder Point Properties LP and Fennimore Dental Group PLLC. It changes "
            "the Office Lease dated March 2, 2025 for Suite 410, 88 Wharf Street.",
            "1. From January 1, 2026, the Premises also include Suite 412, which contains 900 square feet.",
            "2. From January 1, 2026, monthly base rent under Section 2.1 is $10,750.",
            "3. Section 1.3 is changed so that notice to extend must be given at least twelve (12) months before the term ends.",
            "4. All other terms of the Lease stay the same.",
            "Signed on November 10, 2025 by both parties."],
        "Building Rules.pdf": [
            "# Building Rules, 88 Wharf Street",
            "Issued January 2025 by Calder Point Properties LP. These rules apply to all tenants.",
            "1. The building is open from 7 a.m. to 8 p.m. on weekdays. Tenants may enter at other times with a key card.",
            "2. Tenants pay for maintenance of the heating and cooling equipment that serves their own suite.",
            "3. No animals are allowed in the building.",
            "4. Moves of furniture must be booked three (3) business days ahead.",
            "5. Rent is late if it is not received by the tenth day of the month. A late charge of 4% applies.",
            "6. Tenants may sublet up to one quarter of their space after telling the building office."],
        "Broker Summary.pdf": [
            "# Lease Summary for Fennimore Dental Group",
            "Prepared by Ostrow Realty on March 5, 2025. For information only.",
            [["Item", "Detail"], ["Space", "Suite 410, 3,200 square feet"], ["Term", "Five years from May 1, 2025"],
             ["Monthly base rent", "$8,400"], ["Yearly increase", "3.5%"], ["Security deposit", "Two months' rent"],
             ["Extension option", "One, for three years"]],
            "The deposit comes back within sixty (60) days after move-out."],
        "Rent Statement January 2026.pdf": [
            "# Rent Statement, January 2026",
            "Landlord: Calder Point Properties LP. Tenant: Fennimore Dental Group PLLC. Statement date: January 2, 2026.",
            [["Charge", "Amount"], ["Base rent, January 2026", "$10,750"], ["Parking", "$450"], ["Key cards", "$75"],
             ["Total due", "$11,375"]],
            "Please pay by January 15, 2026."],
    }
    le, am, ru, br, st = files
    return Folder("Office lease", "A fictional lease with its amendment, the building rules and a rent statement.", files, conflicts=[
        ("monthly rent changed", {le: "$8,400", am: "$10,750"}),
        ("notice to extend", {le: "nine (9) months", am: "twelve (12) months"}),
        ("who maintains heating and cooling", {le: "at its own cost", ru: "Tenants pay for maintenance"}),
        ("when rent is late", {le: "five (5) days of its due date", ru: "tenth day of the month"}),
        ("subletting", {le: "may not sublet", ru: "may sublet up to one quarter"}),
        ("animals", {le: "except service animals", ru: "No animals are allowed"}),
        ("yearly increase", {le: "3% on each anniversary", br: "3.5%"}),
        ("deposit return", {le: "thirty (30) days after", br: "sixty (60) days after"}),
        ("statement total", {st: "$11,375"}),
    ], traps=[
        {le: "sixty (60) months", br: "Five years from May 1, 2025"},
        {le: "$16,800", br: "Two months' rent"},
        {le: "thirty-six (36) months", br: "One, for three years"},
        {le: "late charge of 4%", ru: "late charge of 4%"},
        {le: "3,200 square feet", am: "900 square feet"},
        {le: "$8,400", st: "$450"},
        {ru: "three (3) business days", le: "five (5) days"},
    ], missing=["Exhibit C"])


def equipment() -> Folder:
    files = {
        "Purchase Agreement.pdf": [
            "# Equipment Purchase Agreement",
            "This Agreement is made on June 9, 2026 between Tarn Valley Brewing Company (the \"Buyer\") and Kestrel Process Systems GmbH "
            "(the \"Seller\") for one model KP-40 canning line (the \"Equipment\").",
            "## 1. Price",
            "1.1 The price is $412,000, including delivery and installation.",
            "1.2 The Buyer will pay 30% on signing, 50% on delivery and 20% on acceptance.",
            "## 2. Delivery",
            "2.1 The Seller will deliver the Equipment by October 15, 2026.",
            "2.2 For each full week of delay the price is reduced by 1%, up to 8% in total.",
            "2.3 Risk of loss passes to the Buyer when the Equipment is unloaded at the Buyer's site.",
            "## 3. Performance",
            "3.1 The Equipment will fill at least 40 cans per minute.",
            "3.2 The Buyer has twenty-one (21) days after installation to test the Equipment and reject it in writing.",
            "## 4. Warranty",
            "4.1 The Seller warrants the Equipment against defects for twenty-four (24) months from acceptance.",
            "4.2 The Seller will send a technician within two (2) business days of a fault being reported during the warranty.",
            "## 5. General",
            "5.1 The laws of the State of Vermont govern this Agreement.",
            "5.2 The Seller's standard terms do not apply, even if they are printed on an order confirmation or invoice.",
            "Signed on June 9, 2026 by both parties."],
        "Order Confirmation.pdf": [
            "# Order Confirmation 7731",
            "Kestrel Process Systems GmbH, June 16, 2026. To: Tarn Valley Brewing Company.",
            "We confirm your order for one KP-40 canning line.",
            [["Item", "Amount"], ["KP-40 canning line", "$389,000"], ["Delivery", "$9,500"], ["Installation", "$13,500"],
             ["Total", "$412,000"]],
            "Expected delivery: week of November 9, 2026.",
            "Payment: 50% with order, 50% before delivery.",
            "Our general terms of sale apply. Place of jurisdiction is Stuttgart, and German law applies."],
        "Warranty Certificate.pdf": [
            "# Warranty Certificate, KP series",
            "Kestrel Process Systems GmbH warrants KP series machines against defects in material and workmanship for twelve (12) months "
            "from delivery.",
            "Wear parts such as seals and belts are covered for six (6) months.",
            "The warranty ends if the machine is serviced by anyone other than a Kestrel technician."],
        "Technical Data Sheet.pdf": [
            "# KP-40 Technical Data",
            "Rated output: 2,400 cans per hour.",
            "Compressed air: 6 bar. Electrical supply: 400 V, three phase.",
            "Machine length: 5.2 m. Weight: 2,150 kg.",
            "Operators needed: two."],
        "Site Plan Note.pdf": [
            "# Note on the Canning Hall",
            "Prepared by Tarn Valley Brewing Company, July 1, 2026, for the electrician and the builder.",
            "The canning line is 17 feet long and weighs about 4,740 pounds.",
            "The hall has a 208 V, three phase supply. No change to the supply is planned.",
            "The line will arrive in the middle of October and will be run by two people.",
            "The electrician will finish within twenty-one (21) days."],
    }
    ag, oc, wa, da, si = files
    return Folder("Canning line purchase", "A fictional machine purchase whose order confirmation and data sheet drifted from the agreement.", files, conflicts=[
        ("payment stages", {ag: "30% on signing", oc: "50% with order"}),
        ("delivery date", {ag: "October 15, 2026", oc: "November 9, 2026"}),
        ("which law applies", {ag: "State of Vermont", oc: "German law"}),
        ("whether standard terms apply", {ag: "standard terms do not apply", oc: "general terms of sale apply"}),
        ("length of warranty", {ag: "twenty-four (24) months", wa: "twelve (12) months"}),
        ("electrical supply", {da: "400 V", si: "208 V"}),
    ], traps=[
        {ag: "40 cans per minute", da: "2,400 cans per hour"},
        {da: "5.2 m", si: "17 feet"},
        {da: "2,150 kg", si: "4,740 pounds"},
        {ag: "October 15, 2026", si: "middle of October"},
        {ag: "$412,000", oc: "$389,000"},
        {ag: "twenty-one (21) days after installation", si: "twenty-one (21) days"},
        {ag: "two (2) business days", wa: "six (6) months"},
    ])


def software() -> Folder:
    files = {
        "Subscription Agreement.pdf": [
            "# Subscription Agreement",
            "This Agreement is made on April 14, 2026 between Orrin Analytics, Inc. (the \"Provider\") and Halvorsen Freight AS (the "
            "\"Customer\") for the Orrin Dispatch service (the \"Service\").",
            "## 1. Subscription",
            "1.1 The subscription covers one hundred and fifty (150) named users.",
            "1.2 The first term is thirty-six (36) months from May 1, 2026. It renews for twelve (12) months at a time unless a party "
            "gives sixty (60) days written notice.",
            "## 2. Fees",
            "2.1 The annual fee is $54,000, invoiced once a year in advance and payable within thirty (30) days.",
            "2.2 The Provider may not raise the fee during the first term.",
            "## 3. Service",
            "3.1 The Service will be available at least 99.5% of each month.",
            "3.2 The Provider will answer critical support requests within one (1) hour, at any time of day.",
            "## 4. Data",
            "4.1 The Provider will delete Customer data within thirty (30) days after this Agreement ends.",
            "4.2 The Provider may not use Customer data to train machine learning models.",
            "## 5. Liability",
            "5.1 Each party's total liability is limited to the fees paid in the twelve (12) months before the claim.",
            "## 6. General",
            "6.1 The documents apply in this order: this Agreement, the Data Processing Addendum, the Service Description.",
            "6.2 Norwegian law governs this Agreement.",
            "Signed on April 14, 2026 by both parties."],
        "Data Processing Addendum.pdf": [
            "# Data Processing Addendum",
            "This Addendum is part of the Subscription Agreement dated April 14, 2026 between Orrin Analytics, Inc. and Halvorsen "
            "Freight AS.",
            "1. Personal data is stored in Norway and Sweden only.",
            "2. The Provider will tell the Customer about a personal data breach within forty-eight (48) hours.",
            "3. The Provider will delete personal data within ninety (90) days after the Subscription Agreement ends.",
            "4. The Provider will give thirty (30) days notice before it engages a new subprocessor.",
            "5. The Provider's liability under this Addendum is limited to twice the annual fee."],
        "Service Description.pdf": [
            "# Orrin Dispatch Service Description",
            "Version 8, February 2026.",
            "Availability target: 99.9% each month, not counting planned maintenance on Sundays from 02:00 to 06:00.",
            "Support hours: weekdays from 08:00 to 17:00 Central European Time.",
            "Customer data is kept in data centres in Norway, Sweden and the United States.",
            "Usage data from all customers is used to improve the prediction models in the Service.",
            "Backups are made every day and kept for thirty (30) days."],
        "Quote 2291.pdf": [
            "# Quote 2291",
            "Orrin Analytics, Inc. for Halvorsen Freight AS, April 2, 2026. Valid for thirty (30) days.",
            [["Item", "Amount per year"], ["Orrin Dispatch, 150 users", "$48,600"], ["Priority support", "$5,400"], ["Total", "$54,000"]],
            "First term: three years. Prices rise by 5% each year.",
            "Breach notice: two days."],
    }
    ag, dp, sd, qu = files
    return Folder("Software subscription", "", files, conflicts=[
        ("when data is deleted", {ag: "thirty (30) days after this Agreement ends", dp: "ninety (90) days after"}),
        ("limit of liability", {ag: "fees paid in the twelve (12) months", dp: "twice the annual fee"}),
        ("availability", {ag: "99.5%", sd: "99.9%"}),
        ("support hours", {ag: "at any time of day", sd: "weekdays from 08:00 to 17:00"}),
        ("where data is kept", {dp: "Norway and Sweden only", sd: "the United States"}),
        ("training on customer data", {ag: "may not use Customer data to train", sd: "used to improve the prediction models"}),
        ("price rises", {ag: "may not raise the fee", qu: "rise by 5% each year"}),
    ], traps=[
        {ag: "thirty-six (36) months", qu: "three years"},
        {dp: "forty-eight (48) hours", qu: "two days"},
        {ag: "$54,000", qu: "$48,600"},
        {ag: "one hundred and fifty (150)", qu: "150 users"},
        {ag: "payable within thirty (30) days", qu: "Valid for thirty (30) days"},
        {ag: "thirty (30) days after this Agreement ends", sd: "kept for thirty (30) days"},
        {ag: "sixty (60) days written notice", dp: "thirty (30) days notice"},
    ])


def venue() -> Folder:
    files = {
        "Venue Hire Agreement.pdf": [
            "# Venue Hire Agreement",
            "This Agreement is made on January 20, 2026 between Larkmoor Hall Trust (the \"Venue\") and Pell and Daughters Events (the "
            "\"Organiser\") for a conference on September 18 and 19, 2026.",
            "1. The hire fee is £14,200 for both days.",
            "2. The Organiser has paid a deposit of £3,550. The rest is due sixty (60) days before the event.",
            "3. No more than 320 people may be in the hall at one time.",
            "4. Doors open at 08:00. The hall must be empty by 22:30.",
            "5. Music must stop at 22:00.",
            "6. If the Organiser cancels more than ninety (90) days before the event, the Venue keeps only the deposit. If it cancels later, "
            "the full hire fee is payable.",
            "7. Outside caterers may be used only with the Venue's written approval.",
            "8. The Organiser will hold public liability insurance of at least £5,000,000.",
            "9. The Venue provides 320 chairs and 40 tables at no extra cost.",
            "Signed by both parties on January 20, 2026."],
        "Catering Agreement.pdf": [
            "# Catering Agreement",
            "Made on March 11, 2026 between Pell and Daughters Events and Saffron Yard Catering Ltd for the conference at Larkmoor Hall on "
            "September 18 and 19, 2026.",
            "1. Saffron Yard will serve lunch and dinner for 360 guests on each day.",
            "2. Dinner ends at 23:00 on both days.",
            "3. The price is £38 per guest per day.",
            "4. Final guest numbers are due fourteen (14) days before the event.",
            "5. Saffron Yard holds public liability insurance of £10,000,000.",
            "6. Cancellation more than thirty (30) days before the event is free of charge."],
        "Venue Rules.pdf": [
            "# Larkmoor Hall, Rules for Hirers",
            "Issued in 2024.",
            "Hirers must use a caterer from the Hall's approved list. Other caterers are not allowed.",
            "Amplified music must end by 10 p.m.",
            "Hirers must hold public liability insurance of at least £2,000,000.",
            "Chairs are hired out at £2.50 each.",
            "Vehicles may unload only at the east gate."],
        "Event Plan.pdf": [
            "# Event Plan, September Conference",
            "Prepared by Pell and Daughters Events, July 6, 2026.",
            "Dates: Friday 18 and Saturday 19 September 2026.",
            "Balance to Larkmoor Hall: £10,650, to be paid by August 28, 2026.",
            "Lunch and dinner each day by Saffron Yard.",
            "The band plays from 20:30 to 21:45.",
            "Deliveries arrive at the east gate from 07:00.",
            [["Cost", "Budget"], ["Hall", "£14,200"], ["Catering", "£27,360"], ["Band", "£2,400"], ["Total", "£43,690"]]],
    }
    ve, ca, ru, pl = files
    return Folder("Conference at Larkmoor Hall", "", files, conflicts=[
        ("number of people", {ve: "No more than 320 people", ca: "360 guests"}),
        ("when the evening ends", {ve: "empty by 22:30", ca: "Dinner ends at 23:00"}),
        ("outside caterers", {ve: "only with the Venue's written approval", ru: "Other caterers are not allowed"}),
        ("insurance the organiser needs", {ve: "£5,000,000", ru: "£2,000,000"}),
        ("cost of chairs", {ve: "no extra cost", ru: "£2.50 each"}),
        ("when the balance is due", {ve: "sixty (60) days before the event", pl: "August 28, 2026"}),
        ("budget total", {pl: "£43,690"}),
    ], traps=[
        {ve: "Music must stop at 22:00", ru: "must end by 10 p.m."},
        {ca: "£10,000,000", ve: "£5,000,000"},
        {ve: "ninety (90) days before the event", ca: "thirty (30) days before the event"},
        {ve: "£14,200", pl: "£10,650"},
        {ca: "£38 per guest per day", pl: "£27,360"},
        {ve: "Music must stop at 22:00", pl: "20:30 to 21:45"},
        {ru: "east gate", pl: "east gate from 07:00"},
    ])


FOLDERS = [software, venue]
