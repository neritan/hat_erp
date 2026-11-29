from hat.website import page_context


def get_context(context):
	# Everyone, logged in or not, gets the website at "/"; logged-in users see "Open Hatix".
	page_context(context, "home")
