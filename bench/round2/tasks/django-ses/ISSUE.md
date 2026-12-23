# Inbound email webhook crashes when AWS_SES_INBOUND_HANDLER is missing or wrong

I use `SESEventWebhookView` as the SNS endpoint for my domain, and SES also sends inbound emails (`Received` notifications) to it. If `AWS_SES_INBOUND_HANDLER` is not usable, the webhook often raises instead of answering, so SNS gets a 500 and keeps resending the same email.

For example, with this in my settings:

```python
AWS_SES_INBOUND_HANDLER = "MyReceiver"  # I forgot the module
```

posting a `Received` notification to the webhook gives:

```
ValueError: not enough values to unpack (expected 2, got 1)
```

I see similar crashes with other unusable values, and when the module that holds my handler fails to import because of an `ImportError` of its own.

## What should happen

A usable value is a full dotted path, `package.module.ClassName`, with no empty parts, whose module can be imported and contains that name. Whenever an inbound email arrives and there is no usable value, the email should be ignored: the webhook answers 200 and does not raise. That holds whether the setting is absent, `None` or empty, is a string that is not such a path, or points to something that cannot be imported, meaning that the module is missing, that importing it raises any kind of `ImportError`, or that the name is not in it.

Each email ignored this way should leave at least one log record of level `WARNING` or higher on the package's loggers (`django_ses` and below). This applies to every such email, not only the first one, because I need to see how many I have lost. I don't mind about the wording or which of those levels is used.

## What should stay the same

- With a usable handler, it is still created with `mail_obj`, `receipt` and `raw_message`, and its `handle(content=...)` is called once per email. If the handler itself raises an exception, that is still logged as an error and answered with 200.
- The SES setup notification (message ID `AMAZON_SES_SETUP_NOTIFICATION`) is still skipped with a 200, without calling a handler and without any warning or error, whatever the setting is.
- Other events, such as opens, clicks and sends, still send their signals whatever the setting is.
