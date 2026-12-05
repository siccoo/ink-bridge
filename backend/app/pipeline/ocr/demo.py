"""Offline demo provider.

Returns a synthetic register table (fake people, deterministic per image) shaped like real
Document AI output, including the messiness real sheets have: values spilling into the next
column, a short phone number, a missing sex. It lets you try the whole review, mapping and
transfer flow without any cloud credentials. It does NOT read the image.
"""

import hashlib
import random

from .base import OcrCell, OcrResult, OcrTable

FIRST = ["Adaeze", "Bola", "Chinedu", "Damilola", "Emeka", "Funke", "Gbenga", "Halima", "Ifeoma", "Kunle",
         "Lola", "Musa", "Ngozi", "Ope", "Segun", "Tunde", "Uche", "Yemi", "Zainab", "Tobi"]
LAST = ["Adewale", "Bello", "Okafor", "Eze", "Lawal", "Ogun", "Balogun", "Nwosu", "Salami", "Afolabi"]
STREETS = ["Market Rd", "Station St", "Church Ave", "School Ln", "Palm Close", "River St", "Unity Rd"]


class DemoOcr:
    name = "demo"

    def extract(self, image_jpeg: bytes, template: dict) -> OcrResult:
        rng = random.Random(hashlib.sha1(image_jpeg[:50000]).hexdigest())
        header = [OcrCell(c["label"], 0.99) for c in template["columns"]]
        keys = [c["key"] for c in template["columns"]]
        rows = []
        for i in range(rng.randint(8, 12)):
            sex = rng.choice(["M", "F"])
            age = str(rng.randint(2, 70))
            address = f"{rng.randint(1, 40)} {rng.choice(STREETS)}"
            phone = "0" + rng.choice(["803", "806", "813", "816", "703", "706", "903"]) + "".join(
                str(rng.randint(0, 9)) for _ in range(7)
            )
            values = {
                "sn": str(i + 1),
                "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                "address": address,
                "age": age,
                "sex": sex,
                "phone": phone,
                "test_result": rng.choice(["NR", "NR", "NR", "R"]),
                "offered": "",
                "accepted": "",
                "remarks": "",
            }
            conf = {k: rng.uniform(0.86, 0.99) for k in values}
            # realistic problems
            if i == 2:  # age + sex spilled into the address column
                values["address"], values["age"], values["sex"] = f"{address}, {age} {sex}", "", ""
            if i == 4:
                values["phone"] = phone[:-2]
                conf["phone"] = 0.62
            if i == 6:
                values["phone"] = "-"
            if i == 7:
                values["sex"] = ""
                conf["name"] = 0.55
            rows.append([OcrCell(values.get(k, ""), conf.get(k, 0.9)) for k in keys])

        form = {"Venue": OcrCell("Demo Pharmacy", 0.95), "Community": OcrCell("Demo Community", 0.93),
                "Date": OcrCell("18/11/26", 0.9), "Activity": OcrCell("Outreach to conduct test in community", 0.9)}
        return OcrResult(provider=self.name, tables=[OcrTable([header], rows)], form_fields=form,
                         meta={"synthetic": True})
