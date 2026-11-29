from hat.website import page_context


def get_context(context):
	page_context(context, "distributors")
	context.join_as = "distributor"
