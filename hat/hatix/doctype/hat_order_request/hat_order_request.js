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
		hat_lock_sent_order(frm);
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

// A Sent order waits for the distributor's answer: the only thing it fills in is the price of the
// lines priced on request. The server refuses any other change (HAT-136); the form shows it.
const HAT_ORDER_INPUTS = [
	"request_type",
	"hotel",
	"distributor",
	"transaction_date",
	"required_by",
	"delivery_address",
	"notes",
];
const HAT_LINE_INPUTS = ["listing", "item_group", "item", "description", "qty", "uom", "rate"];
const HAT_STAFF_ROLES = ["HAT Staff", "System Manager", "Administrator"];

async function hat_lock_sent_order(frm) {
	if (frm.doc.status !== "Sent" || HAT_STAFF_ROLES.some((role) => frappe.user.has_role(role))) {
		return;
	}
	HAT_ORDER_INPUTS.forEach((field) => frm.set_df_property(field, "read_only", 1));
	frm.set_df_property("items", "cannot_add_rows", 1);
	frm.set_df_property("items", "cannot_delete_rows", 1);
	const grid = frm.fields_dict.items.grid;
	HAT_LINE_INPUTS.forEach((field) => grid.update_docfield_property(field, "read_only", 1));

	const on_request = await hat_lines_priced_on_request(frm);
	for (const row of grid.grid_rows || []) {
		for (const field of HAT_LINE_INPUTS) {
			const editable = field === "rate" && on_request.has(row.doc.name);
			row.docfields.find((df) => df.fieldname === field).read_only = editable ? 0 : 1;
			// a row's inline fields are already built: set them too
			row.toggle_editable(field, editable);
		}
	}
	grid.refresh();
}

// The lines the distributor prices: a listing priced on request, or a line without a listing.
// Prices awarded from a quote stand (as in HATOrderRequest.priced_on_request).
async function hat_lines_priced_on_request(frm) {
	if (frm.doc.quote) return new Set();
	const listings = [...new Set(frm.doc.items.map((item) => item.listing).filter(Boolean))];
	const priced_on_request = listings.length
		? await frappe.db.get_list("HAT Listing", {
				filters: { name: ["in", listings], price_type: "Price on Request" },
				fields: ["name"],
				limit: listings.length,
		  })
		: [];
	const names = new Set(priced_on_request.map((listing) => listing.name));
	return new Set(
		frm.doc.items
			.filter((item) => !item.listing || names.has(item.listing))
			.map((item) => item.name)
	);
}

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
