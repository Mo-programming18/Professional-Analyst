"""What a CRM looks like: sections, fields, column names and status words. Data only, no logic.
To support another CRM or language, add its words here."""

# field: (kind, names that belong to this section only, general names used only in the table's main section)
# kinds: id, ref:<section>, text, email, phone, date, amount, currency, percent, number, status
PEOPLE = {
    "email": ("email", "", "email|email address|e mail|email id"),
    "phone": ("phone", "", "phone|phone number|mobile|mobile no|mobile number|telephone|contact number"),
    "address": ("text", "", "address|full address|city|territory"),
    "gender": ("text", "", "gender|sex"),
    "industry": ("text", "", "industry"),
    "company": ("text", "", "company|company name|organization|organization name|organisation"),
    "owner": ("text", "", "owner|assigned to|assigned employee|sales person|salesperson|sales rep|employee|account manager"),
    "notes": ("text", "", "notes|note|remarks|comments"),
}
OWNER = {"owner": PEOPLE["owner"], "notes": PEOPLE["notes"]}
MONEY = {"currency": ("currency", "", "currency|currency code")}

SECTIONS = {
    "leads": {"title": "Leads", "one": "lead", "tables": "lead|leads|prospect|prospects", "fields": {
        "id": ("id", "lead id|lead number|lead no|lead code", "id|number|no|code"),
        "name": ("text", "lead name", "full name|name|first name|contact name"),
        "status": ("status", "lead status", "status"),
        "created": ("date", "lead date|lead created|lead creation date", "creation date|created|created at|created on|create date|created time|date"),
        "source": ("text", "lead source", "source"),
        "type": ("text", "lead type", "type"),
        "rating": ("text", "lead rating|lead score", "rating|score"),
        "segment": ("text", "market segment", "segment"),
        "interest": ("text", "interested product|interested service|interested product service|product interest", "product|service"),
        "budget": ("amount", "estimated budget|budget", ""),
        "follow_up": ("date", "follow up date|next follow up|next contact date", ""),
        "customer": ("ref:customers", "converted customer|converted customer id", "customer id|customer"),
        **PEOPLE, **MONEY}},
    "opportunities": {"title": "Opportunities", "one": "opportunity", "tables": "opportunity|opportunities|deal|deals|pipeline", "fields": {
        "id": ("id", "opportunity id|opportunity number|opportunity no|deal id|deal number", "id|number|no|code"),
        "name": ("text", "opportunity name|deal name|opportunity title", "name|title"),
        "status": ("status", "opportunity status|opportunity stage|deal stage|deal status|sales stage|pipeline stage", "stage|status"),
        "type": ("text", "opportunity type|deal type", "type"),
        "amount": ("amount", "opportunity amount|deal amount|deal value|expected amount|expected value|opportunity value", "amount|value"),
        "probability": ("percent", "probability|win probability|deal probability", ""),
        "close": ("date", "expected closing date|expected close date|expected closing|closing date|close date", ""),
        "created": ("date", "opportunity date|deal created|opportunity created", "creation date|created|created at|created on|create date|created time|date"),
        "source": ("text", "opportunity source|deal source", "source"),
        "reason": ("text", "lost reason|loss reason|reason lost|closed lost reason", ""),
        "lead": ("ref:leads", "", "lead id|lead|related lead|lead number|lead no"),
        "customer": ("ref:customers", "", "customer id|customer|account id|related customer"),
        **OWNER, **MONEY}},
    "customers": {"title": "Customers", "one": "customer", "tables": "customer|customers|client|clients|account|accounts", "fields": {
        "id": ("id", "customer id|customer number|customer no|customer code|client id|account id", "id|number|no|code"),
        "name": ("text", "customer name|client name|account name", "full name|name"),
        "status": ("status", "customer status|client status|account status", "status"),
        "since": ("date", "customer since|client since|customer created", "creation date|created|created at|created on|create date|created time|joined|date"),
        "end": ("date", "customer end date|churn date|lost date|left on", ""),
        "type": ("text", "customer type|client type|account type", "type"),
        "age": ("number", "customer age", "age"),
        **PEOPLE}},
    "activities": {"title": "Activities", "one": "activity", "tables": "activity|activities|task|tasks|follow up|follow ups|event|events|call|calls|meeting|meetings", "fields": {
        "id": ("id", "activity id|task id|activity number", "id|number|no|code"),
        "type": ("text", "activity type|task type", "type"),
        "name": ("text", "activity subject|task subject", "subject|title"),
        "status": ("status", "activity status|task status", "status"),
        "due": ("date", "due date|activity due date|task due date|due on", ""),
        "done": ("date", "completion date|completed on|completed at|completed date", ""),
        "created": ("date", "activity date|activity created", "creation date|created|created at|created on|create date|created time|date"),
        "priority": ("text", "activity priority|task priority", "priority"),
        "lead": ("ref:leads", "", "lead id|lead|related lead"),
        "customer": ("ref:customers", "", "customer id|customer|related customer"),
        "opportunity": ("ref:opportunities", "", "opportunity id|opportunity|deal id|related opportunity"),
        **OWNER}},
    "quotations": {"title": "Quotations", "one": "quotation", "tables": "quotation|quotations|quote|quotes", "fields": {
        "id": ("id", "quotation number|quotation no|quotation id|quote number|quote id|quote no", "id|number|no|code"),
        "status": ("status", "quotation status|quote status", "status"),
        "created": ("date", "quotation date|quote date", "date|creation date|created|created at"),
        "valid_until": ("date", "valid until|valid till|quotation valid until|expiry date", ""),
        "amount": ("amount", "quotation total|quotation amount|quote amount|quote total", "grand total|total|amount|total amount"),
        "product": ("text", "", "product|products|service|item|products services|item name|item code|product name"),
        "quantity": ("number", "", "quantity|qty"),
        "rate": ("number", "", "rate|unit price|price"),
        "discount": ("number", "", "discount|discount amount"),
        "tax": ("number", "", "tax|taxes|tax amount|vat"),
        "customer": ("ref:customers", "", "customer id|customer|customer name|related customer"),
        "opportunity": ("ref:opportunities", "", "opportunity id|opportunity|related opportunity|deal id"),
        **OWNER, **MONEY}},
    "sales": {"title": "Sales", "one": "sale", "tables": "sale|sales|order|orders|sales order|sales orders|invoice|invoices", "fields": {
        "id": ("id", "sales order|sales order id|sales order number|sales order no|order id|order number|order no|sale id|invoice number|invoice id|invoice no", "id|number|no|code"),
        "status": ("status", "sales status|order status|sale status|invoice status", "status"),
        "created": ("date", "order date|sale date|sales date|invoice date", "date|creation date|created|created at"),
        "amount": ("amount", "order total|order amount|sales amount|sale amount|invoice total|invoice amount", "grand total|total|amount|total amount|revenue"),
        "product": ("text", "", "product|products|service|item|products services|item name|item code|product name"),
        "quantity": ("number", "", "quantity|qty"),
        "rate": ("number", "", "rate|unit price|price"),
        "discount": ("number", "", "discount|discount amount"),
        "tax": ("number", "", "tax|taxes|tax amount|vat"),
        "customer": ("ref:customers", "", "customer id|customer|customer name|related customer"),
        "opportunity": ("ref:opportunities", "", "opportunity id|opportunity|related opportunity|deal id"),
        "quotation": ("ref:quotations", "", "quotation number|quotation no|quotation id|quotation|quote id|quote number"),
        **OWNER, **MONEY}},
    "subscriptions": {"title": "Subscriptions", "one": "subscription", "tables": "subscription|subscriptions", "fields": {
        "id": ("id", "subscription id|subscription number|subscription no", "id|number|no|code"),
        "plan": ("text", "subscription plan|plan name|plan", ""),
        "status": ("status", "subscription status", "status"),
        "amount": ("amount", "actual subscription price|subscription price|plan price", "price|amount|actual price"),
        "offer": ("text", "special offer|special customer offer|offer", ""),
        "start": ("date", "subscription start|subscription start date", "start date|start"),
        "end": ("date", "subscription end|subscription end date", "end date|end"),
        "customer": ("ref:customers", "", "customer id|customer|client id|related customer"),
        **MONEY}},
    "support": {"title": "Support requests", "one": "support request", "tables": "support|ticket|tickets|issue|issues|support request|support requests|case|cases", "fields": {
        "id": ("id", "ticket id|ticket number|request id|support request id|case number|issue id", "id|number|no|code"),
        "status": ("status", "support request status|request status|ticket status|case status", "status"),
        "type": ("text", "request type|ticket type|issue type", "type"),
        "created": ("date", "opened|opened on|opening date|opened at|request date", "creation date|created|created at|created on|date"),
        "done": ("date", "resolved on|resolution date|resolved at|closed on", ""),
        "satisfaction": ("number", "customer satisfaction|csat|satisfaction", ""),
        "customer": ("ref:customers", "", "customer id|customer|related customer"),
        **OWNER}},
    "usage": {"title": "User activity log", "one": "log entry", "tables": "usage", "fields": {
        "id": ("id", "log id|session id", "id|number|no"),
        "feature": ("text", "feature|feature name|feature used", "module|screen|page"),
        "time": ("number", "time spent|minutes spent|time spent minutes|duration minutes|hours spent|seconds spent|session duration", "duration|minutes|hours|seconds"),
        "created": ("date", "used on|login date|session date", "date|start time|started|created|timestamp"),
        "owner": ("text", "", "user|user name|username|employee|owner")}},
}

STATUS = {
    "leads": {"new": "new|open|lead", "working": "working|contacted|replied|in progress|nurturing|attempted to contact|interested",
              "qualified": "qualified|opportunity|sql|hot", "unqualified": "unqualified|disqualified|not qualified|junk|junk lead|do not contact|lost|lost quotation|not interested",
              "converted": "converted|customer|won"},
    "opportunities": {"open": "open|new|prospecting|qualification|needs analysis|proposal|proposal sent|negotiation|quotation|replied|in progress|value proposition|discovery",
                      "won": "won|closed won|converted|closed as won", "lost": "lost|closed lost|closed as lost"},
    "customers": {"active": "active|enabled|current", "idle": "idle|inactive|dormant", "lost": "lost|churned|left|former|cancelled"},
    "activities": {"pending": "pending|open|planned|not started|in progress|scheduled|to do|todo|overdue|working|deferred",
                   "completed": "completed|complete|done|closed|held|finished", "cancelled": "cancelled|canceled|not held"},
    "quotations": {"pending": "pending|draft|open|sent|submitted|replied|in review", "accepted": "accepted|ordered|approved|won|confirmed|partially ordered",
                   "rejected": "rejected|declined|lost|denied", "expired": "expired", "cancelled": "cancelled|canceled"},
    "sales": {"draft": "draft|pending|on hold|quotation",
              "confirmed": "confirmed|completed|complete|paid|delivered|to deliver|to bill|to deliver and bill|closed|invoiced|fulfilled|shipped",
              "cancelled": "cancelled|canceled|returned|refunded"},
    "subscriptions": {"active": "active|current|trialing|renewed", "ended": "ended|expired|cancelled|canceled|completed|unsubscribed", "paused": "paused|suspended|on hold"},
    "support": {"open": "open|new|pending|in progress|replied|on hold|waiting", "resolved": "resolved|closed|completed|solved|done"},
    "usage": {},
}
WORDS = {s: {w: std for std, ws in m.items() for w in ws.split("|")} for s, m in STATUS.items()}

LINE_FIELDS = ("product", "quantity", "rate", "discount", "tax")          # may differ between rows of one document
CURRENCY_SIGN = {"€": "EUR", "£": "GBP", "₹": "INR", "₪": "ILS"}   # $, ¥ and ﷼ are used by several currencies
SHARED_SIGNS = "$¥﷼"
CURRENCY_CODES = "USD|EUR|GBP|SAR|AED|JOD|EGP|QAR|KWD|BHD|OMR|ILS|INR|TRY|CAD|AUD|CHF|JPY|CNY|IQD|LBP|SYP|MAD|TND|DZD|LYD|YER|SDG|PKR|NGN|KES|ZAR|BRL|MXN|SGD|MYR|IDR"
