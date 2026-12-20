app_name = "hat"
app_title = "Hatix Marketplace"
app_publisher = "Hatix"
app_description = "Hatix Marketplace, the B2B marketplace that connects hotels with distributors."
app_email = "neritan.milaqi@gmail.com"
app_license = "mit"
app_logo_url = "/assets/hat/images/hatix-app-icon-512.png"
app_home = "/desk/hatix"

# Send non-GET requests for this app's endpoints as native `application/json`
# bodies instead of form-encoded, per-key JSON-stringified values.
use_json_request_body = True

# Apps
# ------------------

required_apps = ["erpnext"]

# Each item in the list will be shown as an app in the apps page
add_to_apps_screen = [
	{
		"name": app_name,
		"logo": app_logo_url,
		"title": app_title,
		"route": app_home,
	}
]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `hat/dock/hat/hat.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# The Hatix look (from the website) for the desk and for Frappe's login pages. Its colours, and
# whether it is on, are set in HAT Settings → Theme (hat/theme.py): docs/specs/desk-theme.md
app_include_css = "hatix-desk.bundle.css"
web_include_css = "hatix-login.bundle.css"
update_website_context = "hat.theme.update_website_context"
# app_include_js = "/assets/hat/js/hat.js"
app_include_js = "hat.bundle.js"

# include js, css files in header of web template
# web_include_css = "/assets/hat/css/hat.css"
# web_include_js = "/assets/hat/js/hat.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "hat/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "hat/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)

# "/" always shows the Hatix website (hat/www/index.html), logged in or not. The home page Frappe
# sends users to after logging in or setting a password stays the desk; only guests get the website.
get_website_user_home_page = "hat.website.home_page"
website_path_resolver = "hat.website.resolve_path"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Setup Wizard
# ------------

# open a fresh site's setup in this app's own UI instead of the desk wizard.
# must be a non-desk route (not under /desk or /app); to customize setup within
# desk, use setup_wizard_stages / setup_wizard_complete instead.
# setup_wizard_url = "/hat/setup"

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "hat.utils.jinja_methods",
# 	"filters": "hat.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "hat.install.before_install"
after_install = "hat.install.after_install"
after_migrate = "hat.install.after_migrate"

boot_session = "hat.boot.boot_session"

permission_query_conditions = {
	"HAT Listing": "hat.hatix.doctype.hat_listing.hat_listing.get_permission_query_conditions",
	"HAT Quote Request": "hat.hatix.doctype.hat_quote_request.hat_quote_request.get_permission_query_conditions",
	"HAT Quote": "hat.hatix.doctype.hat_quote_request.hat_quote_request.get_quote_permission_query_conditions",
	"HAT Distributor Contract": "hat.contracts.get_permission_query_conditions",
	"HAT Order Request": "hat.hatix.doctype.hat_order_request.hat_order_request.get_permission_query_conditions",
}

has_permission = {
	"HAT Listing": "hat.hatix.doctype.hat_listing.hat_listing.has_permission",
	"HAT Quote Request": "hat.hatix.doctype.hat_quote_request.hat_quote_request.has_permission",
	"HAT Quote": "hat.hatix.doctype.hat_quote_request.hat_quote_request.has_quote_permission",
	"HAT Distributor Contract": "hat.contracts.has_permission",
	"HAT Order Request": "hat.hatix.doctype.hat_order_request.hat_order_request.has_permission",
	# HAT staff change marketplace users only (hat/users.py)
	"User": "hat.users.has_permission",
	"Number Card": "hat.hatix.doctype.hat_partnership.hat_partnership.number_card_permission",
	# Hotels and distributors only see Hatix, and can't add workspaces (hat/navigation.py)
	"Workspace": "hat.navigation.desk_layout_permission",
	"Workspace Sidebar": "hat.navigation.desk_layout_permission",
	"Desktop Icon": "hat.navigation.desk_layout_permission",
	"Desktop Layout": "hat.navigation.desk_layout_permission",
}

scheduler_events = {
	"hourly": [
		"hat.hatix.doctype.hat_quote_request.hat_quote_request.close_expired_requests",
		"hat.contracts.hourly",
	],
	"daily": [
		"hat.website.delete_old_messages",
		"hat.cart.empty_unused_carts",
		"hat.verification.expire_verifications",
		"hat.contracts.daily",
	],
}

override_doctype_dashboards = {
	"Item": "hat.hatix.doctype.hat_listing.hat_listing.get_item_dashboard",
	"Supplier": "hat.contracts.get_supplier_dashboard",
}

# Hotels and distributors only see Hatix in the desk (see hat/navigation.py)
doc_events = {
	"Item": {
		"before_insert": "hat.hatix.doctype.hat_listing.hat_listing.set_item_code",
	},
	"Customer": {
		"validate": "hat.clients.validate_customer",
	},
	"Supplier": {
		"validate": [
			"hat.commission.validate_distributor",
			"hat.verification.validate_supplier",
			"hat.contracts.validate_supplier",
		],
	},
	# Saving Stock Settings makes ERPNext reset Item Code to required: put HAT's field settings back
	"Stock Settings": {
		"on_update": "hat.install.restore_field_properties",
	},
	"User": {
		"before_validate": "hat.navigation.apply_module_profile",
		"validate": "hat.users.validate",
		"on_update": "hat.users.sync_permission",
	},
}

# Uploaded files go to S3 object storage when the site has S3 credentials (see hat/storage.py)
write_file = "hat.storage.write_file"
delete_file_data_content = "hat.storage.delete_file_data_content"
override_doctype_class = {
	"File": "hat.storage.HATFile",
}

# Uninstallation
# ------------

# before_uninstall = "hat.uninstall.before_uninstall"
# after_uninstall = "hat.uninstall.after_uninstall"

# Disable / Enable
# ----------------
# Called when this app is logically disabled or re-enabled on a site,
# without uninstalling it. Use this to hide/restore fields this app adds
# to other apps' doctypes.

# before_disable = "hat.uninstall.before_disable"
# after_disable = "hat.uninstall.after_disable"
# before_enable = "hat.install.before_enable"
# after_enable = "hat.install.after_enable"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "hat.utils.before_app_install"
# after_app_install = "hat.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "hat.utils.before_app_uninstall"
# after_app_uninstall = "hat.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "hat.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "hat.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "hat.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["hat.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"hat.tasks.all"
# 	],
# 	"daily": [
# 		"hat.tasks.daily"
# 	],
# 	"hourly": [
# 		"hat.tasks.hourly"
# 	],
# 	"weekly": [
# 		"hat.tasks.weekly"
# 	],
# 	"monthly": [
# 		"hat.tasks.monthly"
# 	],
# }

# Testing
# -------

before_tests = "hat.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "hat.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "hat.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "hat.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["hat.utils.before_request"]
# after_request = ["hat.utils.after_request"]

# Job Events
# ----------
# before_job = ["hat.utils.before_job"]
# after_job = ["hat.utils.after_job"]

# after_file_upload = ["hat.utils.after_file_upload"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"hat.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
export_python_type_annotations = True

# Require all whitelisted methods to have type annotations
require_type_annotated_api_methods = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
