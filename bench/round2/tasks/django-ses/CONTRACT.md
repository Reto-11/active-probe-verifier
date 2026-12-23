# Contract: django-ses

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. When AWS_SES_INBOUND_HANDLER is absent, None or empty, an inbound email is ignored: the webhook answers 200, does not raise, and logs at WARNING or higher on the django_ses loggers.
- S2. When the setting is a string that is not a full dotted path (no dot, or an empty part at the start, middle or end), an inbound email is ignored in the same way, with a 200 and a log record at WARNING or higher.
- S3. When the path cannot be imported (missing module, any ImportError raised while importing it, or the name is not in the module), an inbound email is ignored in the same way, with a 200 and a log record at WARNING or higher.
- S4. Every inbound email ignored for these reasons leaves its own log record at WARNING or higher, not only the first one.
- S5. A usable handler is still created with mail_obj, receipt and raw_message and has handle(content=...) called once per email; exceptions raised by the handler itself are still logged as errors and answered with 200.
- S6. The SES setup notification is still skipped with a 200, no handler call and no warning or error, and other events still send their signals, whatever the setting is.

Left open (no label may depend on these):
- O1. What happens when importing the handler's module raises something other than an ImportError, such as a SyntaxError or RuntimeError.
- O2. What happens when the setting is not a string, for example the handler class itself.
- O3. The wording of the log records, whether they include a traceback, and which level at or above WARNING is used.
- O4. What value the package's own settings object reports when AWS_SES_INBOUND_HANDLER is absent.
