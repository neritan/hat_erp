// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

frappe.listview_settings["HAT Distributor Contract"] = {
	add_fields: ["status", "end_date"],
	get_indicator(doc) {
		const colors = {
			Draft: "gray",
			Sent: "blue",
			Signed: "cyan",
			Active: "green",
			Expired: "orange",
			Terminated: "red",
			Declined: "red",
			Voided: "gray",
			Cancelled: "gray",
		};
		return [__(doc.status), colors[doc.status] || "gray", `status,=,${doc.status}`];
	},
};
