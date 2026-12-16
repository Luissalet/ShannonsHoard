"""Examples, parts and generated in-memory artifacts leave no app data."""
import json
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.anyio
async def test_readonly_helpers_are_declared_and_create_no_data(tmp_path):
    data = tmp_path / 'data'
    params = StdioServerParameters(command=sys.executable, args=['-m', 'shannon.mcp_server'],
        env={**os.environ, 'SHANNON_DATA': str(data)})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {tool.name: tool for tool in (await session.list_tools()).tools}
            for name in ('shannon_examples', 'shannon_parts', 'shannon_firmware_header', 'shannon_enclosure', 'shannon_records',
                         'shannon_health', 'shannon_components', 'shannon_designs', 'shannon_compare_designs', 'family_delivery_get'):
                assert tools[name].annotations.model_dump(by_alias=True)['readOnlyHint'] is True
            for name in ('shannon_check', 'shannon_sensor_study', 'shannon_evaluate_measurements'):
                ann = tools[name].annotations
                assert ann is None or ann.model_dump(by_alias=True).get('readOnlyHint') is not True
            async def call(name, arguments):
                result = await session.call_tool(name, arguments)
                assert not result.is_error
                if result.structured_content is not None:
                    payload = result.structured_content
                    return payload["result"] if set(payload) == {"result"} else payload
                return json.loads(next(block.text for block in result.content if block.type == 'text'))
            example_list = await call('shannon_examples', {})
            assert example_list[0]['uri'] == 'hoard://shannon/example/machine_sensor'
            assert await call('shannon_records', {}) == []
            assert (await call('shannon_records', {'record_id': 'missing'}))['status'] == 'invalid'
            assert not data.exists()
            design = await call('shannon_examples', {'example_id': 'machine_sensor'})
            assert await call('shannon_parts', {})
            assert (await call('shannon_firmware_header', {'design': design}))['status'] == 'ok'
            assert (await call('shannon_enclosure', {'design': design}))['status'] == 'ok'
            listed = await call('shannon_components', {'design': design})
            assert listed['total'] == 9 and listed['incomplete'] == []
            assert await call('shannon_designs', {}) == []
            assert (await call('family_delivery_get', {'request_id': 'never'}))['status'] == 'missing'
            assert not data.exists(), 'Readonly helpers unexpectedly created app data'
            checked = await call('shannon_check', {'design': design})
            record = await call('shannon_records', {'record_id': checked['record_id']})
            assert record['design'] == design
            assert record['uri'] == checked['record_uri']
            assert (await call('shannon_records', {}))[0]['uri'] == record['uri']
