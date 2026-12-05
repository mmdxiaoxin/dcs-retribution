-- Translate the presentation layer only. In particular, do not translate unit
-- names, callback arguments, mission state, radio audio, or plugin internals.
-- DCS menu paths are made of displayed labels, so both paths returned by DCS
-- and paths built manually by plugins must use the same translations.
if dcsRetributionZhCnLoaded then
    return
end
dcsRetributionZhCnLoaded = true

local menu = {
    -- CTLD logistics and JTAC
    ["Check Cargo"] = "查看机上货物",
    ["Troop Transport"] = "人员运输",
    ["Unload / Extract Troops"] = "卸载 / 撤出人员",
    ["Vehicle / FOB Transport"] = "车辆 / 前进基地运输",
    ["Unload Vehicles"] = "卸载车辆",
    ["Load / Extract Vehicles"] = "装载 / 撤出车辆",
    ["Load / Unload FOB Crate"] = "装载 / 卸载前进基地货箱",
    ["Ground Forces"] = "地面部队货箱",
    ["Retribution Crates"] = "战役货箱",
    ["AA short range"] = "近程防空货箱",
    ["AA mid range"] = "中程防空货箱",
    ["AA long range"] = "远程防空货箱",
    ["CTLD Commands"] = "货箱操作",
    ["Load Nearby Crate"] = "装载附近货箱",
    ["Unpack Any Crate"] = "打开附近货箱",
    ["Drop Crate"] = "卸下货箱",
    ["List Nearby Crates"] = "查看附近货箱",
    ["List FOBs"] = "查看前进基地",
    ["Smoke Markers"] = "烟雾标记",
    ["Drop Red Smoke"] = "投放红色烟雾",
    ["Drop Blue Smoke"] = "投放蓝色烟雾",
    ["Drop Orange Smoke"] = "投放橙色烟雾",
    ["Drop Green Smoke"] = "投放绿色烟雾",
    ["Radio Beacons"] = "无线电信标",
    ["List Beacons"] = "查看信标",
    ["Drop Beacon"] = "投放信标",
    ["Remove Closet Beacon"] = "移除最近的信标",
    ["List Radio Beacons"] = "查看无线电信标",
    ["JTAC Status"] = "JTAC 状态",
    ["Reset TGT Selection"] = "恢复自动选择目标",
    ["Next Page"] = "下一页",
    ["Load Standard Group"] = "装载标准步兵组",
    ["Load Anti Air"] = "装载防空组",
    ["Load Anti Tank"] = "装载反坦克组",
    ["Load Mortar Squad"] = "装载迫击炮组",
    ["Load JTAC Group"] = "装载 JTAC 小组",
    ["Load Single JTAC"] = "装载单名 JTAC",
    ["2B11 Mortar"] = "2B11 迫击炮",
    ["Ural-375 Ammo Truck"] = "Ural-375 弹药车",
    ["M-818 Ammo Truck"] = "M-818 弹药车",
    ["FOB Crate - Small"] = "小型前进基地货箱",
    ["HAWK Launcher"] = "HAWK 发射车",
    ["HAWK Search Radar"] = "HAWK 搜索雷达",
    ["HAWK Track Radar"] = "HAWK 跟踪雷达",
    ["HAWK Repair"] = "HAWK 维修货箱",
    ["KUB Launcher"] = "KUB 发射车",
    ["KUB Radar"] = "KUB 雷达",
    ["KUB Repair"] = "KUB 维修货箱",
    ["Patriot Launcher"] = "爱国者发射架",
    ["Patriot Radar"] = "爱国者雷达",
    ["Patriot AMG (optional)"] = "爱国者天线桅杆（可选）",
    ["Patriot Repair"] = "爱国者维修货箱",
    ["Early Warning Radar"] = "预警雷达",

    -- BigEye and EWRS (optional)
    ["Contact Report"] = "请求敌方目标报告",
    ["Friendly Picture"] = "请求友军态势",
    ["GCI Tasking"] = "地面引导任务",
    ["available for tasking"] = "接受引导任务",
    ["tasking out"] = "退出引导任务",
    ["Preferences"] = "首选项",
    ["Reports"] = "报告",
    ["enable contact reports"] = "开启目标报告",
    ["disable contact reports"] = "关闭目标报告",
    ["Units"] = "计量单位",
    ["unit imperial"] = "英制单位",
    ["unit metric"] = "公制单位",
    ["Frequency"] = "报告频率",
    ["high frequency reports"] = "高频报告",
    ["default frequency reports"] = "默认报告频率",
    ["low frequency reports"] = "低频报告",
    ["Cutoff Distance"] = "报告距离限制",
    ["Request Bogey Dope"] = "请求最近敌机信息",
    ["Request Picture"] = "请求空中态势",
    ["Request Friendly Picture"] = "请求友军态势报告",
    ["Set GROUP's reference point"] = "设置编队参考点",
    ["Set to Bullseye"] = "以靶心为参考点",
    ["Set to Self"] = "以自身为参考点",
    ["Set GROUP's measurement units"] = "设置编队计量单位",
    ["Set to Imperial (feet, knts)"] = "使用英制（英尺、节）",
    ["Set to Metric (meters, km/h)"] = "使用公制（米、公里/时）",
    ["Turn Picture Report On/Off"] = "开关空中态势报告",
    ["Message ON"] = "开启报告",
    ["Message OFF"] = "关闭报告",

    -- Electronic warfare and IADS (optional)
    ["Jammer menu"] = "电子干扰",
    ["Defensive Jamming"] = "防御性干扰",
    ["Offensive Jamming"] = "进攻性干扰",
    ["Start Defensive (Self)"] = "开启防御干扰（本机）",
    ["Stop Defensive (Self)"] = "关闭防御干扰（本机）",
    ["Start Defensive (Flight)"] = "开启防御干扰（编队）",
    ["Stop Defensive (Flight)"] = "关闭防御干扰（编队）",
    ["Start Offensive (Self)"] = "开启进攻干扰（本机）",
    ["Stop Offensive (Self)"] = "关闭进攻干扰（本机）",
    ["Start Offensive (Flight)"] = "开启进攻干扰（编队）",
    ["Stop Offensive (Flight)"] = "关闭进攻干扰（编队）",
    ["show IADS Status"] = "显示防空网络状态",
    ["hide IADS Status"] = "隐藏防空网络状态",
    ["show contacts"] = "显示目标",
    ["hide contacts"] = "隐藏目标",
    ["Master Arm On"] = "主武器开关：开",
    ["Master Arm Safe"] = "主武器开关：保险",

    -- Artillery (optional)
    ["Artillery Commands"] = "炮兵指令",
    ["Adjust distance"] = "调整距离",
    ["Adjust direction"] = "调整方向",
    ["request single round"] = "请求单发试射",
    ["request fire for effect"] = "请求效力射击",
    ["adjust fire by 20m"] = "调整射击 20 米",
    ["adjust fire by 50m"] = "调整射击 50 米",
    ["adjust fire by 100m"] = "调整射击 100 米",
    ["adjust fire by 200m"] = "调整射击 200 米",
    ["adjust fire by 500m"] = "调整射击 500 米",
    ["adjust fire North"] = "向北调整射击",
    ["adjust fire North-East"] = "向东北调整射击",
    ["adjust fire East"] = "向东调整射击",
    ["adjust fire South-East"] = "向东南调整射击",
    ["adjust fire South"] = "向南调整射击",
    ["adjust fire South-West"] = "向西南调整射击",
    ["adjust fire West"] = "向西调整射击",
    ["adjust fire North-West"] = "向西北调整射击",
    ["Fire Support"] = "火力支援",
    ["Check Fire"] = "停止射击",
    ["Fire for effect"] = "效力射击",
    ["Adjust Impact Point"] = "调整弹着点",
    ["Adjust Fire"] = "调整射击",
    ["Fire For Effect"] = "效力射击",
    ["Repeat Mission"] = "重复射击任务",
    ["End Mission"] = "结束射击任务",
    ["Cancel Call For Fire"] = "取消火力请求",
    ["Transmit Target Location"] = "发送目标位置",
    ["From Map Marker"] = "使用地图标记",
    ["Refresh List"] = "刷新列表",
    ["Enter MGRS Northing (3 digit)"] = "输入 MGRS 北坐标（3 位）",
    ["Enter MGRS Easting (3 digit)"] = "输入 MGRS 东坐标（3 位）",
    ["Cancel Grid Entry"] = "取消坐标输入",
    ["Manual Grid Entry"] = "手动输入坐标",
    ["Call for Adjust Fire Mission"] = "请求校射任务",
    ["Call for Fire For Effect Mission"] = "请求效力射击任务",
}

local messages = {
    ["No cargo."] = "机上没有货物。",
    ["You are not close enough to friendly logistics to get a crate!"] = "距离友军后勤单位太远，无法领取货箱。",
    ["No more JTAC Crates Left!"] = "JTAC 货箱已用完。",
    ["Delivered FOB Crate 60m at 6'oclock to you"] = "前进基地货箱已卸下，位于本机 6 点钟方向 60 米处。",
    ["FOB Crate dropped back to base"] = "前进基地货箱已卸回基地。",
    ["FOB Crate Loaded"] = "前进基地货箱已装载。",
    ["There are no friendly logistic units nearby to load a FOB crate from!"] = "附近没有可供装载前进基地货箱的友军后勤单位。",
    ["You already have troops onboard."] = "机上已有人员。",
    ["You already have vehicles onboard."] = "机上已有车辆。",
    ["This area has no more reinforcements available!"] = "该区域已无可用增援。",
    ["You are not in a pickup zone and no one is nearby to extract"] = "本机不在装载区内，附近也没有可撤出的人员。",
    ["You are not in a pickup zone"] = "本机不在装载区内。",
    ["No one to unload"] = "没有可卸载的人员。",
    ["Dropped troops back to base"] = "人员已卸回基地。",
    ["Dropped vehicles back to base"] = "车辆已卸回基地。",
    ["No extractable troops nearby!"] = "附近没有可撤出的人员。",
    ["No extractable vehicles nearby!"] = "附近没有可撤出的车辆。",
    ["You must land before you can load a crate!"] = "请先降落，再装载货箱。",
    ["No Crates within 50m to load!"] = "50 米内没有可装载的货箱。",
    ["No Nearby Crates"] = "附近没有货箱。",
    ["Sorry, there are no active FOBs!"] = "目前没有可用的前进基地。",
    ["You can't unpack that here! Take it to where it's needed!"] = "不能在此处打开货箱，请将其运至需要的位置。",
    ["Sorry you must move this crate before you unpack it!"] = "请先移动货箱，再将其打开。",
    ["No friendly crates close enough to unpack"] = "附近没有可打开的友军货箱。",
    ["Finished building FOB! Crates and Troops can now be picked up."] = "前进基地建设完成，可以装载货箱和人员。",
    ["Finished building FOB! Crates can now be picked up."] = "前进基地建设完成，可以装载货箱。",
    ["You are not currently transporting any crates. \n\nTo Pickup a crate - land and use F10 Crate Commands to load one."] = "目前未运输货箱。\n\n请降落后在 F10 货箱操作菜单中装载。",
    ["You were too high! The crate has been destroyed"] = "高度过高，货箱已损毁。",
    ["No Active Radio Beacons"] = "没有正在工作的无线电信标。",
    ["You need to land before you can deploy a Radio Beacon!"] = "请先降落，再投放无线电信标。",
    ["No Radio Beacons within 500m."] = "500 米内没有无线电信标。",
    ["You need to land before remove a Radio Beacon"] = "请先降落，再移除无线电信标。",
    ["No Active JTACs"] = "没有可用的 JTAC。",
    ["Scanning contacts for GCI tasking"] = "正在搜索可用于地面引导的目标。",
    ["Cutoff distance setting applied"] = "报告距离限制已更新。",
    ["Enable contact report"] = "已开启目标报告。",
    ["Disable contact report"] = "已关闭目标报告。",
    ["Enable GCI tasking, stopping reports"] = "已开启地面引导任务，停止常规报告。",
    ["Disable GCI tasking"] = "已关闭地面引导任务。",
    ["Target destroyed, good job"] = "目标已摧毁。",
    ["clean"] = "空域无目标。",
    ["no friendlies"] = "没有友军目标。",
}

local function translate_menu(value)
    if type(value) ~= "string" then
        return value
    end
    if menu[value] then
        return menu[value]
    end
    local troop_count = value:match("^Load Retribution Troops %((%d+)%)$")
    if troop_count then
        return "装载战役步兵组（" .. troop_count .. " 人）"
    end
    local group = value:match("^(.-) TGT Selection$")
    if group then
        return group .. " 目标选择"
    end
    local count = value:match("^(%d+) rounds$")
    if count then
        return count .. " 发"
    end
    -- Preserve a crate's required count while translating its known description.
    local item, required = value:match("^(.-) %((%d+)%)$")
    if item and menu[item] then
        return menu[item] .. " (" .. required .. ")"
    end
    return value
end

local function translate_cargo_line(line)
    local count, weight = line:match("^(%d+) troops onboard %((.-) kg%)$")
    if count then return "机上人员：" .. count .. " 名（" .. weight .. " kg）" end
    count, weight = line:match("^(%d+) vehicles onboard %((.-) kg%)$")
    if count then return "机上车辆：" .. count .. " 辆（" .. weight .. " kg）" end
    weight = line:match("^1 FOB Crate oboard %((.-) kg%)$")
    if weight then return "机上前进基地货箱：1 个（" .. weight .. " kg）" end
    local name
    name, weight = line:match("^1 (.-) crate onboard %((.-) kg%)$")
    if name then return "机上货箱：" .. name .. "（" .. weight .. " kg）" end
    weight = line:match("^Total weight of cargo : (.-) kg$")
    if weight then return "货物总重：" .. weight .. " kg" end
    return line
end

local function translate_message(value)
    if type(value) ~= "string" then return value end
    if messages[value] then return messages[value] end

    -- This exact prefix is emitted by the base plugin if settlement cannot be
    -- recorded. Keep the path and the recovery instructions visible.
    local path = value:match("^Unable to write DCS Retribution state to ([^\n]*)\nYou can abort the mission in DCS Retribution%.")
    if path then
        return "无法将 DCS Retribution 任务状态写入：" .. path ..
            "\n可以在 DCS Retribution 中中止任务。\n\n请在程序的 File/Preferences 中检查 DCS 安装目录，然后重启 DCS Retribution 和 DCS。" ..
            "\n\n也可以退出 DCS 后，将 <DCS安装目录>/Scripts/MissionScripting.lua 替换为 <Retribution目录>/resources/scripts/MissionScripting.lua，随后重启 DCS；每次更新 DCS 后可能需要重新替换。" ..
            "\n\n任务状态无法记录，继续飞行不会保存战果。"
    end

    if value:find("Total weight of cargo : ", 1, true) then
        return (value:gsub("[^\n]+", translate_cargo_line))
    end
    if value:sub(1, 13) == "JTAC STATUS: " then
        value = value:gsub("^JTAC STATUS:", "JTAC 状态：")
        value = value:gsub(", available on (.-),", "，频率 %1，")
        value = value:gsub(" attempting to find selected unit, temporarily targeting ", " 正在寻找指定目标，暂时照射 ")
        value = value:gsub(" targeting selected unit ", " 正在照射指定目标 ")
        value = value:gsub(" targeting ", " 正在照射 ")
        value = value:gsub(" searching for targets", " 正在搜索目标")
        value = value:gsub(" CODE: ", " 激光编码：")
        value = value:gsub("Visual On: ", "可见目标：")
        value = value:gsub("激光编码：UNKNOWN", "激光编码：未知")
        return value
    end

    local group, action, code, position = value:match("^(.-), (.-)%. CODE: (.-)%. POSITION: (.*)$")
    if group and (action:find("lasing new target, ", 1, true)
        or action:find("targeting selected unit, ", 1, true)
        or action:find("selected target reacquired, ", 1, true)) then
        action = action:gsub("selected target reacquired, ", "重新发现指定目标：")
        action = action:gsub("targeting selected unit, ", "正在照射指定目标：")
        action = action:gsub("selected target lost, temporarily lasing new target, ", "指定目标丢失，暂时照射新目标：")
        action = action:gsub("target lost, lasing new target, ", "目标丢失，正在照射新目标：")
        action = action:gsub("target destroyed, lasing new target, ", "目标已摧毁，正在照射新目标：")
        action = action:gsub("lasing new target, ", "正在照射新目标：")
        return group .. "，" .. action .. "。激光编码：" .. code .. "。位置：" .. position
    end
    group = value:match("^JTAC Group (.-) KIA!$")
    if group then return "JTAC 小组 " .. group .. " 已阵亡。" end
    group = value:match("^(.-), target selection reset%.$")
    if group then return group .. "，已恢复自动选择目标。" end
    group = value:match("^(.-), selected target lost%.$")
    if group then return group .. "，指定目标已丢失。" end
    group = value:match("^(.-), selected target destroyed%.$")
    if group then return group .. "，指定目标已摧毁。" end
    group = value:match("^(.-), target lost%.$")
    if group then return group .. "，目标已丢失。" end
    group = value:match("^(.-), target destroyed%.$")
    if group then return group .. "，目标已摧毁。" end

    local name, amount = value:match("^A (.-) crate weighing (.-) kg has been brought out and is at your 12 o'clock $")
    if name then return "已运出 " .. name .. " 货箱，重量 " .. amount .. " kg，位于本机 12 点钟方向。" end
    name, amount = value:match("^Hovering above (.-) crate%. \n\nHold hover for (.-) seconds! \n\nIf the countdown stops you're too far away!$")
    if name then return "正在 " .. name .. " 货箱上方悬停。\n\n请保持悬停 " .. amount .. " 秒；如果倒计时停止，表示距离过远。" end
    name = value:match("^Loaded  (.-) crate!$")
    if name then return "已装载 " .. name .. " 货箱。" end
    name, amount = value:match("^Too low to hook (.-) crate%.\n\nHold hover for (.-) seconds$")
    if name then return "高度过低，无法吊挂 " .. name .. " 货箱。\n\n请保持悬停 " .. amount .. " 秒。" end
    name, amount = value:match("^Too high to hook (.-) crate%.\n\nHold hover for (.-) seconds$")
    if name then return "高度过高，无法吊挂 " .. name .. " 货箱。\n\n请保持悬停 " .. amount .. " 秒。" end
    name = value:match("^You already have a (.-) crate onboard!$")
    if name then return "机上已有 " .. name .. " 货箱。" end
    name = value:match("^(.-) crate has been safely unhooked and is at your 12 o'clock$")
    if name then return name .. " 货箱已安全解挂，位于本机 12 点钟方向。" end
    name = value:match("^(.-) crate has been safely dropped below you$")
    if name then return name .. " 货箱已安全卸至本机下方。" end
    amount = value:match("^Sorry you must wait (.-) seconds before you can get another crate$")
    if amount then return "请等待 " .. amount .. " 秒后再领取货箱。" end
    amount = value:match("^You are not currently transporting any crates%. \n\nTo Pickup a crate, hover for (.-) seconds above the crate$")
    if amount then return "目前未运输货箱。\n\n请在货箱上方悬停 " .. amount .. " 秒进行装载。" end
    amount = value:match("^Too high or too fast to drop troops into combat! Hover below (.-) feet or land%.$")
    if amount then return "高度或速度过高，无法投放人员。请在 " .. amount .. " 英尺以下悬停或降落。" end
    local size, limit, aircraft = value:match("^Sorry %- The group of (.-) is too large to fit%. \n\nLimit is (.-) for (.*)$")
    if size then return "该小组有 " .. size .. " 人，无法装载。\n\n" .. aircraft .. " 的载员上限为 " .. limit .. " 人。" end
    local player, aircraft_type = value:match("^(.-) loaded troops into (.-)$")
    if player then
        return player .. " 已将人员装入 " .. aircraft_type .. "。"
    end
    player, amount, aircraft_type = value:match("^(.-) loaded (%d+) vehicles into (.-)$")
    if player then return player .. " 已将 " .. amount .. " 辆车辆装入 " .. aircraft_type .. "。" end
    player, aircraft_type = value:match("^(.-) fast%-ropped troops from (.-) into combat$")
    if player then return player .. " 已从 " .. aircraft_type .. " 向战区索降人员。" end
    player, aircraft_type = value:match("^(.-) dropped troops from (.-) into combat$")
    if player then return player .. " 已从 " .. aircraft_type .. " 向战区投放人员。" end
    player, aircraft_type = value:match("^(.-) dropped vehicles from (.-) into combat$")
    if player then return player .. " 已从 " .. aircraft_type .. " 向战区投放车辆。" end
    player, aircraft_type = value:match("^(.-) extracted troops in (.-) from combat$")
    if player then return player .. " 已使用 " .. aircraft_type .. " 从战区撤出人员。" end
    player, aircraft_type = value:match("^(.-) extracted vehicles in (.-) from combat$")
    if player then return player .. " 已使用 " .. aircraft_type .. " 从战区撤出车辆。" end
    player, name = value:match("^(.-) successfully deployed (.-) to the field$")
    if player then return player .. " 已在战区部署 " .. name .. "。" end
    if value:sub(1, 15) == "Nearby Crates:\n" then
        return "附近的货箱：\n" .. value:sub(16)
    end
    if value:sub(1, 14) == "FOB Positions:" then
        return "前进基地位置：" .. value:sub(15)
    end
    if value:sub(1, 15) == "Radio Beacons:\n" then
        return "无线电信标：\n" .. value:sub(16)
    end
    name = value:match("^Assigned target (.-)$")
    if name then return "已分配目标 " .. name end
    return value
end

local function translate_path(path)
    if type(path) == "string" then return translate_menu(path) end
    if type(path) ~= "table" then return path end
    local copy = {}
    for key, value in pairs(path) do
        copy[key] = type(key) == "number" and translate_menu(value) or value
    end
    return copy
end

local function wrap_add_unscoped(name)
    local original = missionCommands[name]
    if type(original) ~= "function" then return end
    missionCommands[name] = function(label, path, ...)
        return original(translate_menu(label), translate_path(path), ...)
    end
end

local function wrap_add_scoped(name)
    local original = missionCommands[name]
    if type(original) ~= "function" then return end
    missionCommands[name] = function(scope, label, path, ...)
        return original(scope, translate_menu(label), translate_path(path), ...)
    end
end

local function wrap_remove_unscoped(name)
    local original = missionCommands[name]
    if type(original) ~= "function" then return end
    missionCommands[name] = function(path, ...)
        return original(translate_path(path), ...)
    end
end

local function wrap_remove_scoped(name)
    local original = missionCommands[name]
    if type(original) ~= "function" then return end
    missionCommands[name] = function(scope, path, ...)
        return original(scope, translate_path(path), ...)
    end
end

wrap_add_unscoped("addSubMenu")
wrap_add_unscoped("addCommand")
wrap_add_scoped("addSubMenuForCoalition")
wrap_add_scoped("addCommandForCoalition")
wrap_add_scoped("addSubMenuForGroup")
wrap_add_scoped("addCommandForGroup")
wrap_remove_unscoped("removeItem")
wrap_remove_scoped("removeItemForCoalition")
wrap_remove_scoped("removeItemForGroup")

local function wrap_message(name, scoped)
    local original = trigger.action[name]
    if type(original) ~= "function" then return end
    if scoped then
        trigger.action[name] = function(scope, value, ...)
            return original(scope, translate_message(value), ...)
        end
    else
        trigger.action[name] = function(value, ...)
            return original(translate_message(value), ...)
        end
    end
end

wrap_message("outText", false)
wrap_message("outTextForCoalition", true)
wrap_message("outTextForCountry", true)
wrap_message("outTextForGroup", true)
wrap_message("outTextForUnit", true)
