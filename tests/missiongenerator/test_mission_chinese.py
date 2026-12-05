"""Exercise the mission translation layer with the DCS-compatible Lua 5.1 VM."""

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from typing import cast
from unittest.mock import patch

from lupa.lua51 import LuaRuntime


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "resources/plugins/zh_cn/zh_cn.lua"


STUBS = r"""
calls = {}
messages = {}

local function add(kind, scope, name, path, callback, argument, ...)
    local result = {}
    for i, component in ipairs(path or {}) do result[i] = component end
    result[#result + 1] = name
    table.insert(calls, {kind = kind, scope = scope, name = name, path = path,
        callback = callback, argument = argument, result = result, extra = {...}})
    return result
end

local function remove(kind, scope, path)
    table.insert(calls, {kind = kind, scope = scope, path = path})
end

missionCommands = {
    addSubMenu = function(name, path, ...) return add('add', nil, name, path, nil, nil, ...) end,
    addCommand = function(name, path, cb, callback_arg, ...) return add('command', nil, name, path, cb, callback_arg, ...) end,
    addSubMenuForGroup = function(id, name, path, ...) return add('group', id, name, path, nil, nil, ...) end,
    addCommandForGroup = function(id, name, path, cb, callback_arg, ...) return add('group-command', id, name, path, cb, callback_arg, ...) end,
    addSubMenuForCoalition = function(id, name, path, ...) return add('coalition', id, name, path, nil, nil, ...) end,
    addCommandForCoalition = function(id, name, path, cb, callback_arg, ...) return add('coalition-command', id, name, path, cb, callback_arg, ...) end,
    removeItem = function(path) remove('remove', nil, path) end,
    removeItemForGroup = function(id, path) remove('remove-group', id, path) end,
    removeItemForCoalition = function(id, path) remove('remove-coalition', id, path) end,
}

local function text(scope, value, duration, clear)
    table.insert(messages, {scope = scope, value = value, duration = duration, clear = clear})
end
trigger = {action = {
    outText = function(value, duration, clear) text(nil, value, duration, clear) end,
    outTextForGroup = function(id, value, duration, clear) text(id, value, duration, clear) end,
    outTextForCoalition = function(id, value, duration, clear) text(id, value, duration, clear) end,
    outTextForUnit = function(id, value, duration, clear) text(id, value, duration, clear) end,
    outTextForCountry = function(id, value, duration, clear) text(id, value, duration, clear) end,
}, smokeColor = {Red = 1, Blue = 4, Orange = 3, Green = 0}}
"""


class ChineseMissionTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(STUBS)
        self.lua.execute(PLUGIN.read_text(encoding="utf-8"))

    def test_paths_callbacks_and_unknown_entries(self):
        self.lua.execute(
            """
            local supplied = {'Fire Support', 'Transmit Target Location'}
            local argument = {unit = 'UH-1H', code = 1688}
            local result = missionCommands.addCommandForGroup(
                42, 'From Map Marker', supplied, function(arg) return arg end, argument, true)
            assert(supplied[1] == 'Fire Support' and supplied[2] == 'Transmit Target Location')
            assert(result[1] == '火力支援' and result[2] == '发送目标位置' and result[3] == '使用地图标记')
            assert(calls[1].scope == 42 and calls[1].callback(calls[1].argument) == argument)
            assert(calls[1].extra[1] == true and argument.unit == 'UH-1H' and argument.code == 1688)
            missionCommands.removeItemForGroup(42, {'Fire Support', 'Transmit Target Location'})
            assert(calls[2].path[1] == '火力支援' and calls[2].path[2] == '发送目标位置')
            missionCommands.removeItemForGroup(42, result)
            assert(calls[3].path[3] == '使用地图标记')
            missionCommands.removeItemForGroup(42, 'Fire Support')
            assert(calls[4].path == '火力支援')
            missionCommands.addSubMenuForCoalition(2, 'Unknown custom menu', nil)
            assert(calls[5].name == 'Unknown custom menu' and calls[5].scope == 2)
            local jtac = missionCommands.addSubMenuForGroup(42, 'JTAC Alpha TGT Selection', {'JTAC'})
            assert(jtac[2] == 'JTAC Alpha 目标选择')
            missionCommands.addCommand('show contacts', nil, function() end)
            assert(calls[7].name == '显示目标')
            missionCommands.removeItem({'Fire Support'})
            assert(calls[8].path[1] == '火力支援')
            local troops = missionCommands.addCommandForGroup(42, 'Load Retribution Troops (10)', {'CTLD'})
            assert(troops[2] == '装载战役步兵组（10 人）')
            """
        )

    def test_messages_preserve_values_and_unknown_text(self):
        self.lua.execute(
            r"""
            trigger.action.outTextForGroup(42, 'You already have troops onboard.', 10, true)
            assert(messages[1].value == '机上已有人员。' and messages[1].scope == 42)
            assert(messages[1].duration == 10 and messages[1].clear == true)
            local cargo = '2 troops onboard (230 kg)\n1 M-818 crate onboard (800 kg)\nTotal weight of cargo : 1030 kg\n'
            trigger.action.outTextForGroup(42, cargo, 20)
            assert(messages[2].value == '机上人员：2 名（230 kg）\n机上货箱：M-818（800 kg）\n货物总重：1030 kg\n')
            local status = 'JTAC STATUS: \n\n->Alpha, available on 30.0 FM, targeting T-72 CODE: 1688 @ 42N - MGRS 38T\nVisual On: T-72\n'
            trigger.action.outTextForCoalition(2, status, 10)
            assert(messages[3].value:find('JTAC 状态：', 1, true))
            assert(messages[3].value:find('Alpha，频率 30.0 FM， 正在照射 T-72 激光编码：1688 @ 42N - MGRS 38T', 1, true))
            assert(messages[3].value:find('可见目标：T-72', 1, true))
            trigger.action.outText('A custom briefing 38T KM 12345', 5)
            assert(messages[4].value == 'A custom briefing 38T KM 12345')
            trigger.action.outTextForUnit(15, 'Hovering above HAWK crate. \n\nHold hover for 8 seconds! \n\nIf the countdown stops you\'re too far away!', 5)
            assert(messages[5].value:find('HAWK', 1, true) and messages[5].value:find('8 秒', 1, true))
            trigger.action.outTextForCoalition(2, 'Alpha, lasing new target, T-72. CODE: 1688. POSITION:  @ 42N - MGRS 38T', 10)
            assert(messages[6].value == 'Alpha，正在照射新目标：T-72。激光编码：1688。位置： @ 42N - MGRS 38T')
            trigger.action.outTextForCoalition(2, 'Alpha, selected target lost.', 10)
            assert(messages[7].value == 'Alpha，指定目标已丢失。')
            trigger.action.outTextForCoalition(2, 'Pilot loaded 3 vehicles into C-130J-30', 10)
            assert(messages[8].value == 'Pilot 已将 3 辆车辆装入 C-130J-30。')
            trigger.action.outTextForGroup(42, 'Nearby Crates:\nM-818 crate - kg 253 - 50 m', 10)
            assert(messages[9].value == '附近的货箱：\nM-818 crate - kg 253 - 50 m')
            trigger.action.outTextForGroup(42, 'Radio Beacons:\n30.00 MHz FM', 10)
            assert(messages[10].value == '无线电信标：\n30.00 MHz FM')
            """
        )

    def test_real_ctld_transport_menu_keeps_action_arguments(self):
        self.lua.execute(
            """
            env = {info = function() end, error = function(message) error(message) end,
                setErrorMessageBoxEnabled = function() end}
            timer = {getTime = function() return 100 end, scheduleFunction = function() end}
            coalition = {getPlayers = function() return nil end}
            """
        )
        ctld = ROOT / "resources/plugins/ctld/CTLD.lua"
        self.lua.execute(ctld.read_text(encoding="utf-8"))
        self.lua.execute(
            """
            local player = {getName = function() return 'Pilot' end,
                getTypeName = function() return 'UH-1H' end,
                getCoalition = function() return 2 end}
            ctld.transportPilotNames = {'Pilot'}
            ctld.getTransportUnit = function() return player end
            ctld.getGroupId = function() return 42 end
            ctld.getTransportLimit = function() return 10 end
            ctld.unitCanCarryVehicles = function() return false end
            ctld.isJTACUnitType = function() return false end
            ctld.p = function(value) return tostring(value) end
            ctld.logTrace = function() end
            ctld.addedTo = {}
            ctld.loadableGroups = {{name = 'Retribution Troops (10)', total = 10, inf = 5}}
            ctld.spawnableCrates = {['Retribution Crates'] = {{desc = 'M-818', unit = 'M 818', weight = 253}}}
            ctld.enableSmokeDrop = false
            ctld.enabledRadioBeaconDrop = false
            ctld.JTAC_jtacStatusF10 = false
            ctld.addF10MenuOptions()
            local troop, crate
            for _, call in ipairs(calls) do
                if call.name == '装载战役步兵组（10 人）' then troop = call end
                if call.name == 'M-818' then crate = call end
            end
            assert(troop and troop.path[1] == 'CTLD' and troop.path[2] == '人员运输')
            assert(troop.callback == ctld.loadTroopsFromZone and troop.argument[1] == 'Pilot')
            assert(troop.argument[3].name == 'Retribution Troops (10)' and troop.argument[3].inf == 5)
            assert(crate and crate.path[2] == '战役货箱' and crate.argument[2] == 253)
            """
        )

    def test_real_ctld_jtac_refresh_uses_translated_paths(self):
        self.lua.execute(
            """
            env = {info = function() end, error = function() end,
                setErrorMessageBoxEnabled = function() end}
            timer = {getTime = function() return 100 end, scheduleFunction = function() end}
            local player = {getName = function() return 'Pilot' end}
            coalition = {getPlayers = function() return {player} end}
            mist = {utils = {deepCopy = function(t)
                local copy = {}
                for k, v in pairs(t) do copy[k] = v end
                return copy
            end}}
            """
        )
        ctld = ROOT / "resources/plugins/ctld/CTLD.lua"
        self.lua.execute(ctld.read_text(encoding="utf-8"))
        self.lua.execute(
            """
            ctld.getGroupId = function() return 42 end
            ctld.jtacRadioRefreshDelay = 0
            local target1 = {getName = function() return 'target-1' end, getTypeName = function() return 'T-72' end}
            local target2 = {getName = function() return 'target-2' end, getTypeName = function() return 'BMP-2' end}
            ctld.jtacUnits = {['Alpha'] = {side = 2}}
            ctld.jtacTargetsList = {['Alpha'] = {{unit = target1}, {unit = target2}}}
            ctld.jtacCurrentTargets = {['Alpha'] = {name = 'target-1'}}
            ctld.addJTACRadioCommand(2)
            assert(calls[1].name == 'JTAC')
            assert(calls[2].name == 'JTAC 状态' and calls[2].path[1] == 'JTAC')
            assert(calls[3].kind == 'remove-group' and calls[3].path[2] == '下一页')
            assert(ctld.jtacGroupSubMenuPath.Alpha[2] == 'Alpha 目标选择')
            assert(calls[5].name == '恢复自动选择目标')
            assert(calls[6].name == 'BMP-2(1)' and calls[6].argument.targetName == 'target-2')
            ctld.addJTACRadioCommand(2)
            local removed = false
            for _, call in ipairs(calls) do
                if call.kind == 'remove-group' and call.path[2] == 'Alpha 目标选择' then removed = true end
            end
            assert(removed)
            """
        )

    def test_translation_is_not_installed_twice(self):
        self.lua.execute(PLUGIN.read_text(encoding="utf-8"))
        self.lua.execute(
            """
            local result = missionCommands.addSubMenuForGroup(42, 'Fire Support')
            assert(#calls == 1 and result[1] == '火力支援')
            """
        )

    def test_ctld_radio_speech_keeps_the_original_message(self):
        self.lua.execute(
            """
            env = {info = function() end, error = function() end,
                setErrorMessageBoxEnabled = function() end}
            timer = {getTime = function() return 0 end, scheduleFunction = function() end}
            STTS = {TextToSpeech = function(message) spoken = message end}
            trigger.action.outSoundForCoalition = function() end
            """
        )
        self.lua.execute((ROOT / "resources/plugins/ctld/CTLD.lua").read_text(encoding="utf-8"))
        self.lua.execute(
            """
            ctld.notifyCoalition('No Active JTACs', 10, 2, {freq = '30.0'})
            assert(spoken == 'No Active JTACs')
            assert(messages[1].value == '没有可用的 JTAC。')
            """
        )


class PluginRegistrationTests(unittest.TestCase):
    def test_default_enabled_and_loaded_before_other_plugins(self):
        names = json.loads((ROOT / "resources/plugins/plugins.json").read_text())
        definition = json.loads((ROOT / "resources/plugins/zh_cn/plugin.json").read_text())
        self.assertLess(names.index("zh_cn"), names.index("base"))
        self.assertLess(names.index("zh_cn"), names.index("ctld"))
        self.assertTrue(definition["defaultValue"])
        self.assertFalse(definition.get("skipUI", False))
        self.assertEqual(definition["scriptsWorkOrders"][0]["file"], PLUGIN.name)
        self.assertTrue(PLUGIN.is_file())

    def test_existing_settings_can_disable_plugin(self):
        # Load the real plugin settings code with a minimal settings stand-in;
        # no DCS installation or campaign dependencies are needed for this test.
        class Settings:
            def __init__(self):
                self.plugins = {}

            def initialize_plugin_option(self, identifier, value):
                self.plugins.setdefault(identifier, value)

            def plugin_option(self, identifier):
                return self.plugins[identifier]

            def set_plugin_option(self, identifier, value):
                self.plugins[identifier] = value

        fake_settings = types.ModuleType("game.settings")
        fake_settings.Settings = Settings
        module_name = "mission_chinese_luaplugin_test"
        path = ROOT / "game/plugins/luaplugin.py"
        spec = importlib.util.spec_from_file_location(module_name, path)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"game.settings": fake_settings, module_name: module}):
            spec.loader.exec_module(module)
            plugin = module.LuaPlugin.from_json("zh_cn", PLUGIN.parent / "plugin.json")
            self.assertTrue(plugin.enabled)
            self.assertTrue(plugin.show_in_ui)
            saved = Settings()
            saved.plugins["zh_cn"] = False
            plugin.set_settings(saved)
            self.assertFalse(plugin.enabled)
            plugin.set_value(True)
            self.assertTrue(plugin.enabled)

    def test_mission_generator_respects_the_switch(self):
        from dcs import Mission
        from dcs.action import DoScriptFile
        from game import Game
        from game.missiongenerator.luagenerator import LuaGenerator
        from game.missiongenerator.missiondata import MissionData
        from game.plugins import LuaPluginManager

        plugins = {plugin.identifier: plugin for plugin in LuaPluginManager.plugins()}
        chinese = plugins["zh_cn"]
        ctld = plugins["ctld"]
        previous_chinese, previous_ctld = chinese.get_value, ctld.get_value
        try:
            chinese.set_value(True)
            ctld.set_value(True)
            enabled_mission = Mission()
            enabled = LuaGenerator(cast(Game, None), enabled_mission, cast(MissionData, None))
            enabled.inject_plugins()
            triggers = enabled_mission.triggerrules.triggers
            chinese_load = next(t for t in triggers if t.comment == "Load mission_zh_cn")
            ctld_load = next(t for t in triggers if t.comment == "Load ctld-script")
            self.assertLess(triggers.index(chinese_load), triggers.index(ctld_load))
            self.assertTrue(
                any(isinstance(action, DoScriptFile) for action in chinese_load.actions)
            )

            chinese.set_value(False)
            disabled = LuaGenerator(cast(Game, None), Mission(), cast(MissionData, None))
            disabled.inject_plugins()
            self.assertNotIn("mission_zh_cn", disabled.plugin_scripts)
        finally:
            chinese.set_value(previous_chinese)
            ctld.set_value(previous_ctld)


if __name__ == "__main__":
    unittest.main()
