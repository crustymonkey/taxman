from enphase_api.cloud.authentication import Authentication
from enphase_api.local.gateway import Gateway
from gdata_subm import Gdata
from libtaxman.collector import BaseCollector
from typing import List

import logging


class EnphaseCollector(BaseCollector):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._token = None

    def get_data_for_sub(self) -> Gdata:
        host = self.config['host']
        user = self.config['user']
        passwd = self.config['password']
        serial = self.config['serial']

        gw = Gateway(f'https://{host}')
        if self._token is None:
            logging.info('Token is not set, authenticating and retrieving the token')
            auth = Authentication()
            if not auth.authenticate(user, passwd):
                logging.error(f'Failed to authenticate with user: {user}')
                raise RuntimeError(f'Authentication failure for user: {user}')

            self._token = auth.get_token_for_commissioned_gateway(serial)

        if not gw.login(self._token):
            logging.error('The gateway rejected the auth token')
            raise RuntimeError('The gateway rejected the auth token')

        data = gw.api_call("/production.json?details=1")

        # Prefer the production CT meter; fall back to the microinverter total.
        prod_w = self.cur_watts(data.get("production", []), "production")
        if prod_w is None:
            prod_w = next((e["wNow"] for e in production if e.get("type") == "inverters"), None)
        # There are cases where this value is negative.  Set it to zero in these cases
        if prod_w < 0:
            prod_w = 0

        cons_w = self.cur_watts(data.get("consumption", []), "total-consumption")

        return [
            Gdata(
                plugin='enphase',
                dtype='production',
                dstypes=['gauge'],
                values=[prod_w],
                dsnames=['watts'],
                host=host,
                interval=int(self.config['interval']),
            ),
            Gdata(
                plugin='enphase',
                dtype='consumption',
                dstypes=['gauge'],
                values=[prod_w + cons_w],
                dsnames=['watts'],
                host=host,
                interval=int(self.config['interval']),
            ),
        ]

    def cur_watts(self, entries: list, measure_type: str) -> float | None:
        """
        Return the meter reading of the supplied type
        """
        for entry in entries:
            if (
                entry.get("type") == "eim"
                and entry.get("measurementType") == measure_type
                and entry.get("activeCount", 0) > 0
            ):
                return entry["wNow"]
        return None
