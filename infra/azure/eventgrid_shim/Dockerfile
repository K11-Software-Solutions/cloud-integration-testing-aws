# Local stand-in for Event Grid (there is no Event Grid emulator). See shim.py.
FROM python:3.12-slim
RUN pip install --no-cache-dir azure-storage-blob==12.31.1 azure-servicebus==7.15.0
COPY shim.py /shim.py
CMD ["python", "-u", "/shim.py"]
