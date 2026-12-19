// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

frappe.ui.form.on("HAT Order Request", {
	setup(frm) {
		frm.set_query("listing", "items", () => ({
			filters: { distributor: frm.doc.distributor, published: 1 },
		}));
	},

	refresh(frm) {
		// The Received column only matters when something was missing
		const grid = frm.fields_dict.items.grid;
		grid.update_docfield_property(
			"received_qty",
			"in_list_view",
			frm.doc.delivered_in_part ? 1 : 0
		);
		grid.reset_grid();
	},

	// Delivered in Part asks what arrived first (hat_confirm_receipt); the other actions, Confirm
	// Receipt included, run as usual
	before_workflow_action(frm) {
		if (frm.selected_workflow_action !== "Delivered in Part") return;
		frappe.dom.unfreeze();
		// Left pending: the dialog completes the order itself, so Frappe's own call never runs
		return new Promise(() => hat_confirm_receipt(frm));
	},
});

function hat_confirm_receipt(frm) {
	const data = frm.doc.items.map((item) => ({
		name: item.name,
		description: item.description,
		qty: item.qty,
		uom: item.uom,
		received_qty: item.qty,
		receipt_note: "",
	}));
	const dialog = new frappe.ui.Dialog({
		title: __("Delivered in part: {0}", [frm.doc.name]),
		size: "extra-large",
		fields: [
			{
				fieldtype: "HTML",
				options: `<p class="text-muted">${__(
					"Lower the Received quantity of each product that came short and add a note. The order is completed and marked Delivered in Part, and its total is on what you received."
				)}</p>`,
			},
			{
				fieldname: "lines",
				fieldtype: "Table",
				cannot_add_rows: true,
				cannot_delete_rows: true,
				in_place_edit: true,
				data,
				fields: [
					{ fieldname: "name", fieldtype: "Data", hidden: 1 },
					{
						fieldname: "description",
						fieldtype: "Data",
						label: __("Product"),
						read_only: 1,
						in_list_view: 1,
						columns: 4,
					},
					{
						fieldname: "qty",
						fieldtype: "Float",
						label: __("Ordered"),
						read_only: 1,
						in_list_view: 1,
						columns: 1,
					},
					{
						fieldname: "uom",
						fieldtype: "Data",
						label: __("Unit"),
						read_only: 1,
						in_list_view: 1,
						columns: 1,
					},
					{
						fieldname: "received_qty",
						fieldtype: "Float",
						label: __("Received"),
						in_list_view: 1,
						columns: 1,
					},
					{
						fieldname: "receipt_note",
						fieldtype: "Data",
						label: __("Note"),
						in_list_view: 1,
						columns: 3,
					},
				],
			},
		],
		primary_action_label: __("Complete the Order"),
		async primary_action({ lines }) {
			const short = (lines || []).filter((line) => flt(line.received_qty) < flt(line.qty));
			if (!short.length) {
				frappe.msgprint(
					__("Nothing came short. Lower the Received quantity, or use Confirm Receipt.")
				);
				return;
			}
			const { message: doc } = await frappe.call({
				method: "hat.hatix.doctype.hat_order_request.hat_order_request.confirm_receipt",
				args: {
					order: frm.doc.name,
					lines: (lines || []).map(({ name, received_qty, receipt_note }) => ({
						name,
						received_qty: flt(received_qty),
						receipt_note,
					})),
				},
				freeze: true,
			});
			dialog.hide();
			frappe.model.sync(doc);
			frm.refresh();
			frm.selected_workflow_action = null;
			frm.script_manager.trigger("after_workflow_action");
		},
	});
	dialog.show();
}

frappe.ui.form.on("HAT Order Request Item", {
	async listing(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.listing) return;
		const listing = await frappe.db.get_doc("HAT Listing", row.listing);
		const { message: price } = await frappe.call(
			"hat.hatix.doctype.hat_listing.hat_listing.get_price_for_hotel",
			{ listing: row.listing, hotel: frm.doc.hotel }
		);
		frappe.model.set_value(cdt, cdn, {
			item_group: listing.item_group,
			item: listing.item,
			description: listing.title,
			uom: listing.uom,
			qty: Math.max(row.qty || 0, listing.minimum_qty || 1),
			rate: price.rate,
		});
	},
});
