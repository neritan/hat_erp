from hat.website import page_context


def get_context(context):
	page_context(context, "hotels")
	context.join_as = "hotel"
