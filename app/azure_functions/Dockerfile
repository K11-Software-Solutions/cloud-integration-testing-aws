# The Azure Functions host (Python 3.12) with this app in it. Build context: app/ (see docker-compose.azure.yml),
# so the shared business rules in claims_app/validation.py are copied in next to the Azure code.
#
# Pinned to an exact host build. It matters: older images (for example 4.1036.0) ship extension bundle 4.12,
# whose Service Bus client predates the emulator's connection-string option (UseDevelopmentEmulator=true), so
# the trigger cannot connect ("Connection refused"). This image ships host 4.1055.300 with bundle 4.41.4.
FROM mcr.microsoft.com/azure-functions/python:4.1055.300-9-python3.12
ENV AzureWebJobsScriptRoot=/home/site/wwwroot \
    AzureFunctionsJobHost__Logging__Console__IsEnabled=true \
    AzureWebJobsSecretStorageType=files
COPY azure_functions/requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt
COPY azure_functions/ /home/site/wwwroot/
COPY claims_app/__init__.py claims_app/validation.py /home/site/wwwroot/claims_app/
