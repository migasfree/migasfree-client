# Copyright (c) 2026 Jose Antonio Chavarría <jachavar@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""
Code evaluator mixin (delegates to CodeEvaluatorService).
Maintained for backwards compatibility.
"""

from ..services.evaluator import CodeEvaluatorService
from .renderer import show_stage


class CodeEvaluatorMixin:
    """
    Mixin for executing server-provided code (traits, faults).
    Delegates operations to CodeEvaluatorService.
    """

    @property
    def evaluator_service(self):
        if not hasattr(self, '_evaluator_service') or self._evaluator_service is None:
            self._evaluator_service = CodeEvaluatorService(
                console=getattr(self, 'console', None),
            )
        else:
            if getattr(self, 'console', None) is not None:
                self._evaluator_service.console = self.console
        return self._evaluator_service

    @evaluator_service.setter
    def evaluator_service(self, value):
        self._evaluator_service = value

    def _eval_code(self, name, lang, code, on_error=None):
        return self.evaluator_service.eval_code(
            name=name,
            lang=lang,
            code=code,
            on_error=on_error
            if on_error is not None
            else (self._write_error if hasattr(self, '_write_error') else None),
        )

    def _eval_attributes(self, properties):
        return self.evaluator_service.eval_attributes(
            computer_id=self._computer_id,
            computer_name=self.migas_computer_name,
            graphic_user=self._graphic_user,
            properties=properties,
            on_stage=lambda msg: show_stage(self, msg, stage='attributes'),
            on_ok=self.operation_ok if hasattr(self, 'operation_ok') else None,
            on_failed=self.operation_failed if hasattr(self, 'operation_failed') else None,
            on_error=self._write_error if hasattr(self, '_write_error') else None,
            eval_code_fn=self._eval_code,
        )

    def _eval_faults(self, fault_definitions):
        return self.evaluator_service.eval_faults(
            computer_id=self._computer_id,
            fault_definitions=fault_definitions,
            on_stage=lambda msg: show_stage(self, msg, stage='faults'),
            on_ok=self.operation_ok if hasattr(self, 'operation_ok') else None,
            on_failed=self.operation_failed if hasattr(self, 'operation_failed') else None,
            eval_code_fn=self._eval_code,
        )
