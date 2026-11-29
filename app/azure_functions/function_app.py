"""Azure Functions app (Python v2 programming model): the Azure version of the claims intake lab.

    validator       Service Bus queue trigger on the intake queue (Event Grid BlobCreated events)
    claims_api      HTTP trigger: GET /api/claims/{id}, GET /api/batches/{id}   (own x-api-key check)
    summary         Timer trigger, 06:00 UTC daily
    summary_rerun   HTTP trigger, function-key protected: POST /api/ops/summary?date=YYYY-MM-DD

The logic lives in claims_azure/; the business rules are shared with the AWS version (claims_app/validation.py).
"""
import datetime as dt
import json

import azure.functions as func

from claims_azure import api, summary, validator

app = func.FunctionApp()


@app.function_name("validator")
@app.service_bus_queue_trigger(arg_name="msg", queue_name="%INTAKE_QUEUE%", connection="ServiceBusConnection")
def validator_fn(msg: func.ServiceBusMessage) -> None:
    validator.handle(msg.get_body().decode("utf-8", "replace"), msg.delivery_count, msg.message_id)


@app.function_name("claims_api")
@app.route(route="{resource}/{ident}", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def claims_api(req: func.HttpRequest, context: func.Context) -> func.HttpResponse:
    parts = [req.route_params.get("resource", ""), req.route_params.get("ident", "")]
    status, body, headers = api.handle(req.method, parts, dict(req.headers), context.invocation_id)
    return func.HttpResponse(body, status_code=status, headers=headers)


@app.function_name("summary")
@app.timer_trigger(arg_name="timer", schedule=summary.SCHEDULE, run_on_startup=False, use_monitor=True)
def summary_fn(timer: func.TimerRequest) -> None:
    summary.run(summary.previous_day(), "summary-" + summary.previous_day())


@app.function_name("summary_rerun")
@app.route(route="ops/summary", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def summary_rerun(req: func.HttpRequest, context: func.Context) -> func.HttpResponse:
    day = req.params.get("date") or summary.previous_day()
    try:
        dt.date.fromisoformat(day)
    except ValueError:
        return func.HttpResponse(json.dumps({"error": "date must be YYYY-MM-DD"}), status_code=400,
                                 mimetype="application/json")
    result = summary.run(day, "summary-rerun-" + context.invocation_id)
    return func.HttpResponse(json.dumps(result), status_code=200, mimetype="application/json")
