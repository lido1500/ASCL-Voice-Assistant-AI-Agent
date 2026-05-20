# ASCL Software Platforms and Systems

The lab develops and uses a portfolio of software platforms, simulation
tools, and specialized research systems.

## Foundational tools

The lab uses Reinforcement Learning approaches where intelligent agents
learn to take actions in simulated environments. ROS, the Robot Operating
System, is used as the main framework for building complex robotic systems,
working seamlessly in both simulation and real hardware. Gazebo is used as
the open-source 3D physics simulator that integrates with ROS for testing
robots before real-world deployment.

## DeepXplore — Mobile Robot Navigation with Deep Reinforcement Learning

DeepXplore is a navigation system developed in the lab. It has two
components. The first is optimal waypoint selection for global navigation
based on an evaluation criterion. The second is local navigation with
obstacle detection and avoidance, trained using a deep reinforcement
learning based method. During each step, a waypoint is given to the DRL
algorithm in polar coordinates relative to the current robot pose, with
mapping performed during navigation.

## Basira — Assistive System for the Visually Impaired

Basira is an artificial intelligence system that helps people with visual
impairments using a voice-based model to read books and printed texts and
to clarify images included in those texts. The system reached a high level
of accuracy in its text recognition and image description tasks.

## ExoKnee — Adaptive Synergetic Motion Control for Wearable Knee-Assistive System

ExoKnee is a wearable knee-rehabilitation system that uses adaptive
synergetic control for trajectory tracking of joint position. It is used
for the rehabilitation of patients with lower-limb disabilities. The
system uses adaptive synergetic control laws to estimate uncertainties in
the knee-assistive system parameters, and includes an optimization
algorithm to tune the controller for best tracking performance.

## RoboAfocon — Robotic Arm Maneuvering

RoboAfocon is a control system for maneuvering a robotic arm to track
desired angular positions. It uses adaptive fractional-order sliding mode
control to handle uncertainties and external disturbances. The adaptive
method estimates the unknown bounds of disturbances during operation.

## Colona — Deep Learning for Colon Cancer Diagnosis

Colona is an optimized deep learning system for enhanced detection and
diagnosis of colon cancer, addressing the problem of inaccurate detection
in traditional methods.

## WindFormer — Deep Learning for Wind Power Forecasting

WindFormer is a deep-learning-based forecasting system for spatial dynamic
wind power prediction. It was developed by exploring multiple dimensions
including deep learning models, feature selection, scaling methods,
look-back window sizes, and optimizers. The system contributes to
advancing wind power forecasting accuracy and grid stability.

## RobcoKemia — Robust Control of Leukemia Therapy

RobcoKemia is a robust control system for leukemia therapy. It uses a
fractional-order finite-time sliding mode control approach to model the
dynamics of leukemic cell spread and explore treatment strategies including
chemotherapy. The model supports research on leukemia causes and
identification of novel drug targets.

## Rac-Arm — Robust Adaptive Control of 2-DoF Robotic Arm

Rac-Arm is an adaptive fractional-order integral sliding mode control
system for a two-degree-of-freedom robotic arm. It compensates for the
complex and highly nonlinear dynamics of such systems, including errors,
disturbances, and frictional forces, to deliver robust and sustainable
tracking performance.
