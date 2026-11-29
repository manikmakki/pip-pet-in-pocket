"""Clock-controlled anonymous arrival vocal policy; no camera or audio device."""
import unittest
from visual_attention import ArrivalVoice


class ArrivalTests(unittest.TestCase):
    def setUp(self):self.policy=ArrivalVoice();self.at=100.

    def frame(self,faces=0,hands=0,**changes):
        self.at+=.5
        values=dict(at=self.at,faces=faces,hands=hands,
                    command={'active':True,'kind':'face','state':'attend'},now=self.at+.1)
        values.update(changes)
        return self.policy.observe(**values)

    def absence(self):
        for _ in range(21):self.assertIsNone(self.frame())

    def arrival(self):
        self.assertIsNone(self.frame(1));self.assertIsNone(self.frame(1))
        return self.frame(1)

    def test_initial_presence_and_repeated_return_glances_stay_silent(self):
        for i in range(60):
            self.assertIsNone(self.frame(1,command={'active':True,'kind':'face',
                                                  'state':'attend' if i%2 else 'return_glance'}))

    def test_confirmed_arrival_produces_one_offer_then_continuous_presence_is_quiet(self):
        self.absence();event=self.arrival()
        self.assertEqual(event['event_id'],'arrival-1')
        self.assertEqual(event['triggered_at'],self.at+.1)
        for _ in range(260):self.assertIsNone(self.frame(1))

    def test_brief_detection_loss_does_not_rearm(self):
        self.frame(1)
        for _ in range(19):self.assertIsNone(self.frame())
        self.assertIsNone(self.arrival())

    def test_unknown_time_and_camera_restart_are_not_absence(self):
        for _ in range(20):self.frame()
        self.at+=20
        self.assertIsNone(self.arrival())
        self.absence();self.policy.reset();self.assertIsNone(self.arrival())

    def test_controls_consume_evidence_and_do_not_resume_a_queued_greeting(self):
        for fields in ({'allowed':False},{'at':float('nan')},{'now':self.at+100},{'faces':True}):
            self.policy.reset();self.absence();self.assertIsNone(self.frame(**fields))
            self.assertIsNone(self.arrival())

    def test_hand_attention_consumes_opportunity_without_later_call(self):
        self.absence();self.assertIsNone(self.frame(1,1))
        for _ in range(8):self.assertIsNone(self.frame(1))

    def test_unselected_face_does_not_emit_delayed_call(self):
        self.absence()
        for _ in range(6):self.assertIsNone(self.frame(1,command={'active':False}))
        for _ in range(5):self.assertIsNone(self.frame(1))

    def test_cooldown_survives_reset_and_only_a_later_absence_rearms(self):
        self.absence();self.assertIsNotNone(self.arrival())
        self.policy.reset();self.absence();self.assertIsNone(self.arrival())
        for _ in range(240):self.frame(1)
        self.absence();self.assertEqual(self.arrival()['event_id'],'arrival-2')


if __name__=='__main__':unittest.main(verbosity=2)
