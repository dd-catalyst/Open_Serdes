# Open_Serdes

Open_Serdes 是用于 NRZ / PAM4 电链路的 Python 行为级仿真器。它从发射电压波形算到判决点，分别追踪 CTLE、VGA 和 ADC 的误差，并计算同一组 FFE 抽头对每个噪声源的影响。

## 运行

需要 Python 3.9+ 和 NumPy。在仓库根目录执行以下命令。

```sh
python -m pip install -e .
python -m open_serdes
python -m open_serdes --board low-loss --length-m 0.20
python -m open_serdes --config examples/112gbd.json --json
python -m unittest discover -s tests -v
```

默认链路为 56 GBd PAM4（112 Gb/s 原始线速）、0.6 Vpp 差分摆幅、10 cm 匹配带状线、7 位 1 Vpp ADC 和 9 抽头 RX FFE。另附 112 GBd PAM4 示例。配置文件可以覆盖 `Link`、`Receiver` 和 `Board` 的字段。用 `--json` 可取得完整输入参数、FFE 系数、预测与波形预算、过载比例及实际误码计数。

## 默认链路的噪声预算

两列电压分别位于数字化接口和均衡器输出。FFE 的有效主游标归一到 1，惩罚列与恢复相同主游标的单抽头增益比较。下表为固定种子 7 的 32,768 个符号。

| 误差源 | ADC 处仿真 RMS (mV) | FFE 后仿真 RMS (mV) | FFE 后解析 RMS (mV) | 仿真惩罚 (dB) |
|---|---:|---:|---:|---:|
| CTLE 输入等效噪声 | 0.687 | 1.327 | 1.327 | 2.53 |
| VGA 输入等效噪声 | 0.522 | 0.905 | 0.906 | 1.59 |
| ADC 采样热噪声 | 1.009 | 1.803 | 1.790 | 1.85 |
| ADC 孔径抖动 | 0.657 | 1.177 | 1.176 | 1.88 |
| ADC 量化误差 | 2.253 | 4.026 | 4.036 | 1.86 |

此处最大的单项是量化误差。ADC 过载比例为零，剩余 ISI 为 3.448 mV RMS。量化误差与削顶、信号可能相关，因此总误差直接由组合波形计算。

## 信道长度实验

![56 GBd PAM4 下两种板材的插损，以及 FR-4 链路中各级噪声的 FFE 惩罚](docs/channel-sweep.png)

左图使用相同的导体损耗系数，右图显示各源在等主游标基准下的解析惩罚。安装 Matplotlib 后，运行 `python -m examples.channel_sweep` 可重新生成图。

固定发射、接收机和抽头数，每个长度重新计算 FFE 系数。`--length-m` 可复现每一行。表中的 BER 计数均为 FEC 前结果。

| FR-4 长度 | 28 GHz 插损 | FFE 白噪声惩罚 | 判决点信号与总误差功率比 | 误比特数 / 总比特数 |
|---:|---:|---:|---:|---:|
| 5 cm | 6.88 dB | 0.29 dB | 37.42 dB | 0 / 65,536 |
| 10 cm | 13.76 dB | 1.87 dB | 31.55 dB | 0 / 65,536 |
| 20 cm | 27.53 dB | 8.04 dB | 16.26 dB | 31 / 65,536 |
| 30 cm | 41.29 dB | 13.22 dB | 7.74 dB | 6,977 / 65,536 |

换成低损耗板材预设后，10 cm 走线的 28 GHz 插损为 2.53 dB。上述数值是给定几何损耗假设下的仿真结果。材料参数锚定在 10 GHz，28 GHz 和 56 GHz 均经过外推。零误码只描述本次记录。

## Python 接口

```python
from open_serdes import BOARDS, Link, Receiver, simulate

result = simulate(
    Link(length_m=0.20, pre_taps=2, post_taps=8),
    Receiver(vga_gain_db=3, adc_bits=8),
    BOARDS["fr4"],
)
print(result["noise"]["vga"])
```

当前版本覆盖匹配板级直通链路、线性模拟前端、理想定时选相和定点 ADC。连接器反射、串扰、时钟恢复环路、DFE 和 FEC 属于后续可扩展的环节。物理假设、材料数据和参考实现核验记录见[建模说明](docs/model.md)。
