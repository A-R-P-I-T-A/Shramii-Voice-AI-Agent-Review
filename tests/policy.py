import unittest
from tests.business import desk,incoming


def command(action,target,actor="manager",reason="Demo decision"):
    return desk.run(dict(action=action,target=target,actor=actor,reason=reason))


class Rules(unittest.TestCase):
    def setUp(self):
        desk.reset()

    def test_clock(self):
        incoming(1,1)
        command("fail",2)
        command("advance",1140)
        self.assertIn("confirmed",incoming(1))
        self.assertIn("pending",incoming(2))
        self.assertIn("No active",incoming(3))
        self.assertIn("Late response",incoming(3,1))
        with desk.session() as db:
            assert db.execute("SELECT max(attempts) n FROM notifications WHERE customer=2").fetchone()["n"]==3
            assert db.execute("SELECT count(*) n FROM tickets WHERE customer=2").fetchone()["n"]>=1

    def test_expiry(self):
        incoming(1,2)
        command("advance",29)
        self.assertIn("held",incoming(11))
        command("advance",1)
        self.assertIn("No active",incoming(11))
        self.assertIn("held",incoming(13))
        self.assertIn("accepted",incoming(13,1))

    def test_takeover(self):
        command("support",1)
        self.assertEqual(command("claim",1,"Mira"),"Claimed")
        self.assertEqual(command("claim",1,"Ravi"),"Unavailable")
        self.assertIn("Paused",incoming(1,2))
        self.assertIn("Emergency",incoming(1,message="burning smell"))
        command("advance",5)
        self.assertEqual(command("ack",2,"Asha"),"Unavailable")
        self.assertEqual(command("ack",2,"Joy"),"Acknowledged")
        self.assertEqual(command("resolve",1,"Ravi"),"Unavailable")
        self.assertIn("Resolved",command("resolve",1,"Mira"))
        self.assertIn("pending",incoming(1))

    def test_leave(self):
        self.assertEqual(command("leave",2,"Anu"),"Denied")
        result=command("leave",1,"Anu")
        self.assertIn("10 reassigned to 2",result)
        self.assertIn("unresolved",incoming(1))
        self.assertEqual(command("approve",1,"Anu"),"Denied")
        self.assertIn("retain",command("retain",1))
        self.assertIn("approve",command("approve",1))
        self.assertIn("No active",incoming(1))
        self.assertIn("15:00",incoming(10))
        with desk.session() as db:
            assert db.execute("SELECT reason FROM events WHERE actor='manager' AND action='approve'").fetchone()


    def test_retry_records(self):
        command("fail",1)
        command("advance",60)
        with desk.session() as db:
            assert db.execute("""SELECT count(*) n FROM delivery_attempts a JOIN notifications n
                ON a.notification=n.id WHERE customer=1 AND a.status='failed'""").fetchone()["n"]==3
        self.assertIn("Human review",incoming(1,2,reject=True))
        self.assertIn("pending",incoming(1))
