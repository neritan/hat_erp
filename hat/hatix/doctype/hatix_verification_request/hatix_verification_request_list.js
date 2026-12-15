frappe.listview_settings["HATix Verification Request"] = {
	get_indicator(doc) {
		const color = {
			Draft: "gray",
			"Pending Review": "orange",
			Approved: "green",
			Rejected: "red",
			Expired: "gray",
			Revoked: "red",
		}[doc.status];
		return [__(doc.status), color, `status,=,${doc.status}`];
	},
};
