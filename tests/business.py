import unittest
from concurrent.futures import ThreadPoolExecutor
from backend.operations import Desk

desk=Desk(True)


def incoming(cid,intent=5,**changes):
    product="fridge" if cid in (3,6,9,12,15) else "washer"
    request=dict(action="incoming",phone=f"{cid:010}",product=product+"-A",name=f"Demo {cid}",
                 intent=intent,approved=True,hour=15)
    return desk.run({**request,**changes})


class Business(unittest.TestCase):
    def setUp(self):
        desk.reset()

    def test_identity(self):
        self.assertIn("Human review",incoming(1,2,phone="0000000099"))
        self.assertIn("Human review",incoming(1,2,product="fridge-A"))
        self.assertIn("pending",incoming(1,name="dEMO 1",phone="+91 00000 00001"))
        self.assertIn("approval",incoming(1,2,approved=False))
        self.assertEqual(incoming(1,1),"Confirmed")

    def test_interrupts(self):
        self.assertIn("Emergency",incoming(1,2,name="",message="Smoke! Do not call me again"))
        with desk.session() as db:
            assert db.execute("SELECT opted_out FROM customers WHERE id=1").fetchone()["opted_out"]
            assert db.execute("SELECT responder FROM alerts").fetchone()["responder"]=="Asha"

    def test_skills_and_retries(self):
        self.assertIn("retained",incoming(10,3,hour=9))
        self.assertIn("15:00",incoming(10))
        self.assertIn("technician 2",incoming(15,4,hour=17))
        self.assertIn("Booked",incoming(1,3,hour=17))
        self.assertIn("held",incoming(11))
        self.assertEqual(incoming(11,2),"declined")
        self.assertIn("held",incoming(13))
        self.assertEqual(incoming(13,1),"accepted")
        self.assertIn("confirmed",incoming(13))

    def test_concurrent(self):
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda _:incoming(1,2),range(2)))
        self.assertCountEqual(results,["Cancelled","No active visit"])
        self.assertIn("held",incoming(11))
        self.assertIn("retained",incoming(10,3,hour=9))

    def test_no_capacity(self):
        self.assertEqual(incoming(15,4,hour=9),"Waitlisted")
        self.assertIn("No active",incoming(15))
