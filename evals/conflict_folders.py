"""Two labelled folders used only for testing. Nothing in the detector was tuned on them.

Every conflict and every trap was decided while writing the text, before the detector was run.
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
    return Folder("Office lease", "", files, conflicts=[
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
    return Folder("Canning line purchase", "", files, conflicts=[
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


FOLDERS = [lease, equipment]
