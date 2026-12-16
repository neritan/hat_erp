frappe.query_reports["Hatix Sales by Distributor"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -3),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			fieldname: "hotel",
			label: __("Client"),
			fieldtype: "Link",
			options: "Customer",
			get_query: () => ({ filters: hat.clients.filters() }),
		},
		{
			fieldname: "client_sector",
			label: __("Sector"),
			fieldtype: "Link",
			options: "HAT Client Sector",
		},
		{
			fieldname: "client_type",
			label: __("Type"),
			fieldtype: "Link",
			options: "HAT Client Type",
			get_query: () => {
				const sector = frappe.query_report.get_filter_value("client_sector");
				return { filters: sector ? { sector } : {} };
			},
		},
		{
			fieldname: "distributor",
			label: __("Distributor"),
			fieldtype: "Link",
			options: "Supplier",
			get_query: () => ({ filters: { supplier_group: "Distributor" } }),
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: [
				"",
				"Sent",
				"Quoted",
				"Accepted",
				"Delivered",
				"Completed",
				"Rejected",
				"Cancelled",
			],
		},
	],
};
