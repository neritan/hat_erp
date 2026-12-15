# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class HATSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		default_commission_rate: DF.Percent
		legal_entity: DF.Data | None
		verification_badge_name: DF.Data
		verification_grace_days: DF.Int
		website_address: DF.SmallText | None
		website_email: DF.Data | None
		website_phone: DF.Data | None
	# end: auto-generated types

	_DOCTYPE_NAME = "HAT Settings"

	def validate(self):
		from hat.commission import validate_settings

		validate_settings(self)

	def on_update(self):
		from hat.theme import on_settings_update
		from hat.verification import on_settings_update as update_badge_label

		on_settings_update(self)
		update_badge_label(self)
