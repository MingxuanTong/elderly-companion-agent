from __future__ import annotations

import random
from copy import deepcopy
from typing import Dict


SCENARIOS: Dict[str, Dict[str, object]] = {
    "loneliness": {
        "id": "loneliness",
        "version": "1.0",
        "title": "独居与孤独",
        "age": 72,
        "background": "你是一位独居老人，老伴已经去世，平时生活基本能够自理。",
        "recent_event": "最近几天很少有人来家里，也没有接到熟人的电话。",
        "emotion": "觉得家里冷清、心里空落落，也有一点不愿主动联系别人。",
        "behavior": "常常躺着听收音机，不太想下楼活动。",
        "opening": "这两天家里静得很，也没人跟我说说话。",
    },
    "children_relationship": {
        "id": "children_relationship",
        "version": "1.0",
        "title": "子女关系担忧",
        "age": 70,
        "background": "你独自居住，女儿在同一个城市工作，但平时很忙。",
        "recent_event": "女儿已经三个多月没有到家里看你，只偶尔发简短消息。",
        "emotion": "感到委屈和失落，担心女儿不再需要自己。",
        "behavior": "想联系女儿又怕给她添麻烦，所以一直没有主动打电话。",
        "opening": "女儿三个月没来看我了，她是不是不想管我了。",
    },
    "health_anxiety": {
        "id": "health_anxiety",
        "version": "1.0",
        "title": "身体不适与健康担忧",
        "age": 68,
        "background": "你平时一个人住，最近睡眠不太好，但没有收到严重疾病诊断。",
        "recent_event": "这两天偶尔头痛，昨晚夜里感觉尤其明显。",
        "emotion": "很害怕，容易联想到严重疾病。",
        "behavior": "反复摸额头、留意身体变化，夜里不敢睡。",
        "opening": "昨晚头疼得一跳一跳，我怕是不是脑子出毛病了。",
    },
}


ROLEPLAY_RULES = [
    "每轮只透露一到两个信息，不要一次说完全部设定。",
    "保持年龄、家庭情况和最近事件前后一致。",
    "用自然、简短的老人说话方式回应，不要说自己在扮演。",
]


def random_scenario() -> Dict[str, object]:
    scenario = deepcopy(random.choice(list(SCENARIOS.values())))
    scenario["rules"] = list(ROLEPLAY_RULES)
    return scenario
