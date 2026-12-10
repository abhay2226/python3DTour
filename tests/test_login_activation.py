import unittest
from unittest.mock import MagicMock, patch

from frontend import login


class StopRerun(Exception):
    pass


class ActivationLoginTests(unittest.TestCase):
    def test_magic_link_activation_uses_password_without_sending_otp(self):
        state = {
            "pending_access_activation": {
                "username": "buyer",
                "property_title": "Test Property",
            }
        }
        query_params = {"access_token": "activation-token"}
        streamlit = MagicMock()
        streamlit.session_state = state
        streamlit.query_params = query_params
        streamlit.text_input.side_effect = ["buyer", "correct-password"]
        streamlit.form_submit_button.return_value = True
        streamlit.rerun.side_effect = StopRerun
        user_record = {
            "name": "Test Buyer",
            "email": "buyer@example.test",
            "role": "user",
        }

        with (
            patch.object(login, "st", streamlit),
            patch.object(login, "get_user", return_value=user_record),
            patch.object(login, "check_password", return_value=True),
            patch.object(login, "activate_property_access") as activate,
            patch.object(login, "issue_otp") as issue_otp,
            patch.object(login, "persist_auth_session") as persist,
        ):
            with self.assertRaises(StopRerun):
                login._signin_tab()

        activate.assert_called_once_with("activation-token", "buyer")
        issue_otp.assert_not_called()
        self.assertNotIn("access_token", query_params)
        self.assertNotIn("pending_access_activation", state)
        persist.assert_called_once_with(
            {
                "username": "buyer",
                "name": "Test Buyer",
                "email": "buyer@example.test",
                "role": "user",
            }
        )


if __name__ == "__main__":
    unittest.main()
